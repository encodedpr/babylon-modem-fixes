/* SPDX-License-Identifier: GPL-2.0-only */
/* Guest-only fixture. Requires review and build validation before use. */
#include <kunit/test.h>
#include <kunit/resource.h>
#include <linux/completion.h>
#include <linux/delay.h>
#include <linux/kthread.h>
#include "mhi_mbim_test_api.h"

struct fixture_skb_record { struct list_head node; struct sk_buff *skb; bool freed; };
struct mhi_mbim_test {
 struct kunit *test;
 struct list_head records;
 spinlock_t ownership_lock;
 atomic_t ownership_errors;
 struct mhi_mbim_context mbim;
 struct mhi_device device;
 struct mhi_controller controller;
 struct sk_buff_head queue;
 unsigned int capacity;
 atomic_t fail_after, allocated, freed;
 struct completion alloc_entered, alloc_release, stopped;
 bool block_alloc;
 struct task_struct *stop_task;
};
static struct mhi_mbim_test *mhi_fixture;
static bool fixture_owns(struct mhi_device *d)
{ return mhi_fixture && d == &mhi_fixture->device; }
static struct sk_buff *fixture_alloc(struct mhi_device *d, unsigned int size, gfp_t gfp)
{
 struct mhi_mbim_test *f = mhi_fixture;
 struct sk_buff *skb;
 struct fixture_skb_record *record;
 unsigned long flags;
 int n;
 if (!fixture_owns(d)) return alloc_skb(size, gfp);
 if (READ_ONCE(f->block_alloc)) {
  complete(&f->alloc_entered);
  wait_for_completion(&f->alloc_release);
 }
 n = atomic_read(&f->fail_after);
 if (n >= 0 && atomic_cmpxchg(&f->fail_after, n, n ? n - 1 : -1) == n && !n)
  return NULL;
 skb = alloc_skb(size, gfp);
 if (skb) {
  record = kmalloc(sizeof(*record), gfp);
  if (!record) { kfree_skb(skb); return NULL; }
  record->skb = skb; record->freed = false;
  spin_lock_irqsave(&f->ownership_lock, flags);
  list_add(&record->node, &f->records);
  spin_unlock_irqrestore(&f->ownership_lock, flags);
  atomic_inc(&f->allocated);
 }
 return skb;
}
static int fixture_free_desc(struct mhi_device *d, enum dma_data_direction dir)
{
 if (!fixture_owns(d)) return mhi_get_free_desc_count(d, dir);
 return mhi_fixture->capacity - skb_queue_len(&mhi_fixture->queue);
}
static bool fixture_full(struct mhi_device *d, enum dma_data_direction dir)
{
 if (!fixture_owns(d)) return mhi_queue_is_full(d, dir);
 return !fixture_free_desc(d, dir);
}
static int fixture_queue(struct mhi_device *d, enum dma_data_direction dir,
 struct sk_buff *skb, size_t len, enum mhi_flags flags)
{
 if (!fixture_owns(d)) return mhi_queue_skb(d, dir, skb, len, flags);
 if (fixture_full(d, dir)) return -ENOSPC;
 skb_queue_tail(&mhi_fixture->queue, skb);
 return 0;
}
static void fixture_free(struct mhi_device *d, struct sk_buff *skb)
{
 struct fixture_skb_record *record;
 unsigned long flags;
 bool found = false;
 if (!fixture_owns(d) || !skb) { dev_kfree_skb_any(skb); return; }
 spin_lock_irqsave(&mhi_fixture->ownership_lock, flags);
 list_for_each_entry(record, &mhi_fixture->records, node) {
  if (record->skb == skb && !record->freed) { record->freed = true; found = true; break; }
 }
 spin_unlock_irqrestore(&mhi_fixture->ownership_lock, flags);
 if (!found) { atomic_inc(&mhi_fixture->ownership_errors); return; }
 atomic_inc(&mhi_fixture->freed);
 dev_kfree_skb_any(skb);
}
static void fixture_worker_free(struct mhi_device *d, struct sk_buff *skb)
{
 if (fixture_owns(d)) fixture_free(d, skb); else kfree_skb(skb);
}
static void fixture_unprepare(struct mhi_device *d)
{
 struct sk_buff *skb;
 struct mhi_result result = { .transaction_status = -ENOTCONN };
 if (!fixture_owns(d)) { mhi_unprepare_from_transfer(d); return; }
 while ((skb = skb_dequeue(&mhi_fixture->queue))) {
  result.buf_addr = skb;
  mhi_mbim_dl_callback(d, &result);
 }
}
static void fixture_unregister(struct mhi_device *d)
{
 if (!fixture_owns(d)) wwan_unregister_ops(&d->mhi_cntrl->mhi_dev->dev);
}
static int fixture_stop_thread(void *data)
{
 struct mhi_mbim_test *f = data;
 mhi_mbim_remove(&f->device);
 complete_all(&f->stopped);
 while (!kthread_should_stop()) schedule_timeout_interruptible(HZ);
 return 0;
}
static void fixture_device_release(struct device *dev) { }
static void fixture_cleanup(void *data)
{
 struct mhi_mbim_test *f = data;
 struct fixture_skb_record *record, *next;
 complete_all(&f->alloc_release);
 if (f->stop_task) { wait_for_completion(&f->stopped); kthread_stop(f->stop_task); }
 else mhi_mbim_remove(&f->device);
 KUNIT_EXPECT_EQ(f->test, atomic_read(&f->ownership_errors), 0);
 KUNIT_EXPECT_EQ(f->test, atomic_read(&f->allocated), atomic_read(&f->freed));
 list_for_each_entry_safe(record, next, &f->records, node) { if (!record->freed) kfree_skb(record->skb); list_del(&record->node); kfree(record); }
 mhi_fixture = NULL;
 put_device(&f->device.dev);
 kfree(f);
}
struct mhi_mbim_test *mhi_mbim_test_create(struct kunit *test, unsigned int capacity)
{
 struct mhi_mbim_test *f;
 if (mhi_fixture || !capacity) return NULL;
 f = kzalloc(sizeof(*f), GFP_KERNEL);
 if (!f) return NULL;
 f->test = test;
 INIT_LIST_HEAD(&f->records);
 spin_lock_init(&f->ownership_lock);
 f->capacity = capacity;
 atomic_set(&f->fail_after, -1);
 skb_queue_head_init(&f->queue);
 init_completion(&f->alloc_entered); init_completion(&f->alloc_release);
 init_completion(&f->stopped);
 device_initialize(&f->device.dev);
 f->device.dev.release = fixture_device_release;
 if (dev_set_name(&f->device.dev, "mhi-mbim-kunit")) { put_device(&f->device.dev); kfree(f); return NULL; }
 f->device.mhi_cntrl = &f->controller;
 f->controller.mhi_dev = &f->device;
 f->mbim.mdev = &f->device; f->mbim.rx_queue_sz = capacity;
 f->mbim.mru = MHI_DEFAULT_MRU;
 spin_lock_init(&f->mbim.tx_lock); spin_lock_init(&f->mbim.rx_refill_lock);
 INIT_DELAYED_WORK(&f->mbim.rx_refill, mhi_net_rx_refill_work);
 dev_set_drvdata(&f->device.dev, &f->mbim);
 mhi_fixture = f;
 if (kunit_add_action_or_reset(test, fixture_cleanup, f)) return NULL;
 return f;
}
void mhi_mbim_test_fail_allocation_once(struct mhi_mbim_test *f, unsigned int n) { atomic_set(&f->fail_after, n); }
void mhi_mbim_test_schedule(struct mhi_mbim_test *f) { mhi_mbim_schedule_refill(&f->mbim, 0); }
int mhi_mbim_test_wait_posts(struct mhi_mbim_test *f, unsigned int n, unsigned long timeout)
{
 unsigned long end = jiffies + timeout;
 do { if (atomic64_read(&f->mbim.rx_posts) >= n) return 0; msleep(5); } while (time_before(jiffies, end));
 return -ETIMEDOUT;
}
int mhi_mbim_test_complete(struct mhi_mbim_test *f, int status)
{
 struct sk_buff *skb = skb_dequeue(&f->queue);
 struct mhi_result r = { .buf_addr = skb, .transaction_status = status };
 if (!skb) return -ENOENT;
 mhi_mbim_dl_callback(&f->device, &r); return 0;
}
void mhi_mbim_test_snapshot(struct mhi_mbim_test *f, struct mhi_mbim_test_snapshot *s)
{
 s->rx_posts = atomic64_read(&f->mbim.rx_posts);
 s->rx_alloc_failures = atomic64_read(&f->mbim.rx_alloc_failures);
 s->rx_queue_failures = atomic64_read(&f->mbim.rx_queue_failures);
 s->rx_completions = atomic64_read(&f->mbim.rx_completions);
 s->rx_completion_errors = atomic64_read(&f->mbim.rx_completion_errors);
 s->queued = skb_queue_len(&f->queue); s->allocated = atomic_read(&f->allocated);
 s->freed = atomic_read(&f->freed); s->stopping = READ_ONCE(f->mbim.stopping);
}
void mhi_mbim_test_block_alloc(struct mhi_mbim_test *f) { WRITE_ONCE(f->block_alloc, true); }
int mhi_mbim_test_wait_alloc_entered(struct mhi_mbim_test *f, unsigned long timeout)
{ return wait_for_completion_timeout(&f->alloc_entered, timeout) ? 0 : -ETIMEDOUT; }
int mhi_mbim_test_stop_async(struct mhi_mbim_test *f)
{
 f->stop_task = kthread_run(fixture_stop_thread, f, "mbim-test-stop");
 if (IS_ERR(f->stop_task)) { int err = PTR_ERR(f->stop_task); f->stop_task = NULL; return err; }
 return 0;
}
int mhi_mbim_test_wait_stopping(struct mhi_mbim_test *f, unsigned long timeout)
{
 unsigned long end = jiffies + timeout;
 do { if (READ_ONCE(f->mbim.stopping)) return 0; msleep(5); } while (time_before(jiffies, end));
 return -ETIMEDOUT;
}
void mhi_mbim_test_release_alloc(struct mhi_mbim_test *f) { complete_all(&f->alloc_release); }
int mhi_mbim_test_wait_stopped(struct mhi_mbim_test *f, unsigned long timeout)
{ return wait_for_completion_timeout(&f->stopped, timeout) ? 0 : -ETIMEDOUT; }







