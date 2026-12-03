# Delivery uncertain (alert DeliveryUncertain)

Meaning: a publish had no confirmed receipt (lost reply, 202, partial effect). The batch is in state `uncertain` or `manual_recovery`.

1. Do not send the batch again. NullShift never resends after an ambiguous effect.
2. Run the reconciler. It reads the target back with the readback credential and sets `CONFIRMED` only on an authenticated receipt or a matching readback.
3. If the readback shows no effect, a person with the `approver` role decides the recovery. Record the decision in the audit log.
4. If the readback shows a partial effect, ask the IGA owner to repair the target, then reconcile again.
