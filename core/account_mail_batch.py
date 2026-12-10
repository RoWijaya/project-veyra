from core.password_recovery import deliver_password_recovery, due_password_recovery


def deliver_account_mail_batch(*, limit, per_queue_limit=None, stopping=lambda: False):
    per_queue_limit = per_queue_limit or limit
    recovery = list(
        due_password_recovery()
        .order_by("next_attempt_at", "pk")
        .values_list("pk", "next_attempt_at")[:per_queue_limit]
    )
    jobs = [
        (due_at, pk, deliver_password_recovery)
        for pk, due_at in recovery
    ]
    jobs.sort(key=lambda job: (job[0], str(job[1])))

    processed = 0
    for _, pk, deliver in jobs[:limit]:
        if stopping():
            break
        deliver(pk)
        processed += 1
    return processed
