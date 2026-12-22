// SPDX-License-Identifier: GPL-2.0-only
/* Test-only fixture must drive the candidate worker, callback and stop paths. */
#include <kunit/test.h>
#include <linux/errno.h>
#include <linux/jiffies.h>
#include <linux/module.h>
#include "mhi_mbim_test_api.h"

#define WAIT (3 * HZ)

static void partial_alloc_retries(struct kunit *test)
{
	struct mhi_mbim_test *f = mhi_mbim_test_create(test, 8);
	struct mhi_mbim_test_snapshot s;

	KUNIT_ASSERT_NOT_ERR_OR_NULL(test, f);
	mhi_mbim_test_fail_allocation_once(f, 3);
	mhi_mbim_test_schedule(f);
	KUNIT_ASSERT_EQ(test, mhi_mbim_test_wait_posts(f, 8, WAIT), 0);
	mhi_mbim_test_snapshot(f, &s);
	KUNIT_EXPECT_EQ(test, s.rx_alloc_failures, (u64)1);
	KUNIT_EXPECT_EQ(test, s.rx_posts, (u64)8);
	KUNIT_EXPECT_EQ(test, s.queued, 8U);
}

static void completion_refills(struct kunit *test)
{
	struct mhi_mbim_test *f = mhi_mbim_test_create(test, 8);
	struct mhi_mbim_test_snapshot s;
	int i;

	KUNIT_ASSERT_NOT_ERR_OR_NULL(test, f);
	mhi_mbim_test_schedule(f);
	KUNIT_ASSERT_EQ(test, mhi_mbim_test_wait_posts(f, 8, WAIT), 0);
	for (i = 0; i < 4; i++)
		KUNIT_ASSERT_EQ(test, mhi_mbim_test_complete(f, -EIO), 0);
	KUNIT_ASSERT_EQ(test, mhi_mbim_test_wait_posts(f, 12, WAIT), 0);
	mhi_mbim_test_snapshot(f, &s);
	KUNIT_EXPECT_EQ(test, s.rx_completions, (u64)4);
	KUNIT_EXPECT_EQ(test, s.rx_completion_errors, (u64)4);
	KUNIT_EXPECT_EQ(test, s.queued, 8U);
}

static void disconnect_does_not_refill(struct kunit *test)
{
	struct mhi_mbim_test *f = mhi_mbim_test_create(test, 8);
	struct mhi_mbim_test_snapshot s;
	int i;

	KUNIT_ASSERT_NOT_ERR_OR_NULL(test, f);
	mhi_mbim_test_schedule(f);
	KUNIT_ASSERT_EQ(test, mhi_mbim_test_wait_posts(f, 8, WAIT), 0);
	for (i = 0; i < 4; i++)
		KUNIT_ASSERT_EQ(test, mhi_mbim_test_complete(f, -ENOTCONN), 0);
	KUNIT_EXPECT_EQ(test, mhi_mbim_test_wait_posts(f, 9, HZ), -ETIMEDOUT);
	mhi_mbim_test_snapshot(f, &s);
	KUNIT_EXPECT_EQ(test, s.rx_completions, (u64)4);
	KUNIT_EXPECT_EQ(test, s.queued, 4U);
}

static void stop_waits_for_worker(struct kunit *test)
{
	struct mhi_mbim_test *f = mhi_mbim_test_create(test, 8);
	struct mhi_mbim_test_snapshot s;

	KUNIT_ASSERT_NOT_ERR_OR_NULL(test, f);
	mhi_mbim_test_block_alloc(f);
	mhi_mbim_test_schedule(f);
	KUNIT_ASSERT_EQ(test, mhi_mbim_test_wait_alloc_entered(f, WAIT), 0);
	KUNIT_ASSERT_EQ(test, mhi_mbim_test_stop_async(f), 0);
	KUNIT_EXPECT_EQ(test, mhi_mbim_test_wait_stopping(f, WAIT), 0);
	/* Always release the blocked worker before any fatal assertion. */
	mhi_mbim_test_release_alloc(f);
	KUNIT_ASSERT_EQ(test, mhi_mbim_test_wait_stopped(f, WAIT), 0);
	mhi_mbim_test_snapshot(f, &s);
	KUNIT_EXPECT_TRUE(test, s.stopping);
	KUNIT_EXPECT_EQ(test, s.queued, 0U);
	KUNIT_EXPECT_EQ(test, s.allocated, s.freed);
	mhi_mbim_test_schedule(f);
	KUNIT_EXPECT_EQ(test, mhi_mbim_test_wait_posts(f, (unsigned int)s.rx_posts + 1, HZ), -ETIMEDOUT);
}

static struct kunit_case mhi_mbim_cases[] = {
	KUNIT_CASE(partial_alloc_retries), KUNIT_CASE(completion_refills),
	KUNIT_CASE(disconnect_does_not_refill), KUNIT_CASE(stop_waits_for_worker), {}
};
static struct kunit_suite mhi_mbim_suite = { .name = "mhi-mbim-guest", .test_cases = mhi_mbim_cases };
kunit_test_suite(mhi_mbim_suite);
MODULE_LICENSE("GPL");
