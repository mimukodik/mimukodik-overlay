------------------------------ MODULE Cutover ------------------------------
EXTENDS Naturals
CONSTANT Early
VARIABLES admission, holder, remote, wake, newOwner, afterFreeze
vars == <<admission,holder,remote,wake,newOwner,afterFreeze>>
Init == /\ admission = "old" /\ holder = "empty" /\ remote = "absent"
        /\ wake = "none" /\ newOwner = FALSE /\ afterFreeze = FALSE
Reserve == /\ admission = "old" /\ holder = "empty" /\ holder' = "starting"
           /\ UNCHANGED <<admission,remote,wake,newOwner,afterFreeze>>
Start == /\ holder = "starting" /\ holder' = "running"
         /\ UNCHANGED <<admission,remote,wake,newOwner,afterFreeze>>
SendMerge == /\ holder = "running" /\ remote = "absent" /\ remote' = "submitted"
             /\ UNCHANGED <<admission,holder,wake,newOwner,afterFreeze>>
Accept == /\ remote = "submitted" /\ remote' = "accepted"
          /\ UNCHANGED <<admission,holder,wake,newOwner,afterFreeze>>
Freeze == /\ admission = "old" /\ admission' = "draining"
          /\ UNCHANGED <<holder,remote,wake,newOwner,afterFreeze>>
Terminal == /\ remote = "accepted" /\ remote' \in {"applied","failed"}
            /\ afterFreeze' = (admission = "draining")
            /\ UNCHANGED <<admission,holder,wake,newOwner>>
Reconcile == /\ holder = "running" /\ remote \in {"applied","failed"}
             /\ holder' = "retired" /\ wake' = IF remote = "applied" THEN "owed" ELSE "none"
             /\ UNCHANGED <<admission,remote,newOwner,afterFreeze>>
ConsumeWake == /\ wake = "owed" /\ wake' = "paid"
               /\ UNCHANGED <<admission,holder,remote,newOwner,afterFreeze>>
Drained == holder \in {"empty","retired"} /\ wake # "owed"
           /\ remote \notin {"submitted","accepted"}
TakeLane == /\ admission = "draining" /\ ~newOwner /\ (Drained \/ (Early /\ remote = "accepted"))
            /\ newOwner' = TRUE /\ UNCHANGED <<admission,holder,remote,wake,afterFreeze>>
Work == Freeze \/ Start \/ SendMerge \/ Accept \/ Terminal \/ Reconcile \/ ConsumeWake \/ TakeLane
Spec == Init /\ [][Work \/ Reserve]_vars /\ WF_vars(Work)
SafeCutover == newOwner => admission = "draining" /\ Drained
CutoverFinishes == <>newOwner
NoLateSettlement == ~(newOwner /\ remote = "applied" /\ afterFreeze /\ wake = "paid")
=============================================================================
