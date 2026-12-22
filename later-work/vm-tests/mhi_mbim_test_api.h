/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef MHI_MBIM_TEST_API_H
#define MHI_MBIM_TEST_API_H

#include <linux/types.h>
struct kunit;
struct mhi_mbim_test;

struct mhi_mbim_test_snapshot {
	u64 rx_posts, rx_alloc_failures, rx_queue_failures;
	u64 rx_completions, rx_completion_errors;
	unsigned int queued, allocated, freed;
	bool stopping;
};

/* Cleanup releases blocked workers before joining, then frees all skbs once. */
struct mhi_mbim_test *mhi_mbim_test_create(struct kunit *test, unsigned int capacity);
/* Fail exactly one allocation after `successes` successful allocations. */
void mhi_mbim_test_fail_allocation_once(struct mhi_mbim_test *fixture, unsigned int successes);
void mhi_mbim_test_schedule(struct mhi_mbim_test *fixture);
int mhi_mbim_test_wait_posts(struct mhi_mbim_test *fixture, unsigned int target, unsigned long timeout);
/* Remove one queued skb, then invoke the candidate's actual DL callback. */
int mhi_mbim_test_complete(struct mhi_mbim_test *fixture, int status);
void mhi_mbim_test_snapshot(struct mhi_mbim_test *fixture, struct mhi_mbim_test_snapshot *snapshot);
/* Block only allocation in worker context; never wait under a spinlock. */
void mhi_mbim_test_block_alloc(struct mhi_mbim_test *fixture);
int mhi_mbim_test_wait_alloc_entered(struct mhi_mbim_test *fixture, unsigned long timeout);
int mhi_mbim_test_stop_async(struct mhi_mbim_test *fixture);
int mhi_mbim_test_wait_stopping(struct mhi_mbim_test *fixture, unsigned long timeout);
void mhi_mbim_test_release_alloc(struct mhi_mbim_test *fixture);
int mhi_mbim_test_wait_stopped(struct mhi_mbim_test *fixture, unsigned long timeout);
#endif
