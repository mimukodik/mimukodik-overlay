----------------------------- MODULE Lifecycle -----------------------------
EXTENDS Design
VARIABLE life
all == <<vars,life>>
LifeInit == Init /\ life = [phase |-> "active", now |-> 0, deadline |-> 2,
    owner |-> "worker", died |-> FALSE, diedPending |-> FALSE, deleted |-> {},
    pushed |-> <<>>, owned |-> {}, cleaned |-> {}, retired |-> {}, wake |-> {}, outcome |-> "none"]
TickClock == /\ life.phase = "active" /\ life.now < life.deadline
             /\ life' = [life EXCEPT !.now = @+1] /\ UNCHANGED vars
Die == /\ life.phase = "active" /\ ~life.died /\ lane.tag \in {"testing","landing","settling"}
       /\ life' = [life EXCEPT !.owner = "dead", !.died = TRUE, !.diedPending = (provider.state = "pending")]
       /\ UNCHANGED vars
Takeover == /\ life.phase = "active" /\ life.owner = "dead"
            /\ life' = [life EXCEPT !.owner = "ticker"] /\ UNCHANGED vars
PushOwned == /\ PushTrain /\ life' = [life EXCEPT !.pushed = Append(@,B.ref),
                                     !.owned = @ \cup {<<B.ref,Tip(B)>>}]
RemoveBranch ==
    /\ life.phase = "active" /\ lane.tag = "testing" /\ life.deleted = {}
    /\ <<B.ref,Tip(B)>> \in git.refs
    /\ git' = [git EXCEPT !.refs = @ \ {<<B.ref,Tip(B)>>}]
    /\ life' = [life EXCEPT !.deleted = {B.ref}]
    /\ UNCHANGED <<lane,provider,other,audit>>
ReplaceMissing ==
    /\ lane.tag = "testing" /\ <<B.ref,Tip(B)>> \notin git.refs
    /\ lane' = IF B.attempt = 2 THEN Stage("retry-later",B)
               ELSE IF Mutation = "reuse-ref" THEN Stage("push",B) ELSE Build(Plan(2,git.main),1)
    /\ life' = [life EXCEPT !.deadline = life.now+2]
    /\ UNCHANGED <<git,provider,other,audit>>
TimeOut == /\ lane.tag = "testing" /\ life.now >= life.deadline /\ Tested(B) \notin git.green
           /\ lane' = Stage("deadline-expired",B) /\ UNCHANGED <<git,provider,other,audit,life>>
SettleRequest == /\ Reconcile
                 /\ life' = IF lane'.tag = "building" THEN [life EXCEPT !.deadline = life.now+2] ELSE life
BeginCleanup ==
    /\ lane.tag \in {"done","deadline-expired","retry-later"}
    /\ life' = [life EXCEPT !.phase = "cleanup", !.outcome = lane.tag]
    /\ UNCHANGED vars
Worker ==
    /\ life.phase = "active" /\ life.owner # "dead"
    /\ \/ (BuildOne \/ Submit \/ ReadMemberHead \/ AckPR \/ Finish) /\ UNCHANGED life
       \/ (ObserveGreen /\ <<B.ref,Tip(B)>> \in git.refs /\ UNCHANGED life)
       \/ PushOwned \/ ReplaceMissing \/ TimeOut \/ SettleRequest \/ BeginCleanup
ProviderWork == life.phase = "active" /\ ApplyPatch /\ UNCHANGED life
Cleanup ==
    /\ life.phase = "cleanup"
    /\ \E owned \in life.owned \ life.cleaned :
           /\ \A pair \in git.refs : pair[1] = owned[1] => pair = owned
           /\ git' = [git EXCEPT !.refs = @ \ {owned}]
           /\ life' = [life EXCEPT !.cleaned = @ \cup {owned}]
    /\ UNCHANGED <<lane,provider,other,audit>>
WakeId == DeliveryId(Repo,B.generation,"wake")
ReleaseLane ==
    /\ life.phase = "cleanup" /\ life.cleaned = life.owned
    /\ provider.state = "ready"
    /\ life' = [life EXCEPT !.phase = "released", !.retired = {B.generation}, !.wake = {WakeId}]
    /\ lane' = Stage("idle",B) /\ UNCHANGED <<git,provider,other,audit>>
DeliverWake == /\ life.phase = "released" /\ WakeId \in life.wake
               /\ life' = [life EXCEPT !.phase = "woken", !.wake = {}] /\ UNCHANGED vars
Progress == Worker \/ ProviderWork \/ Takeover \/ Cleanup \/ ReleaseLane \/ DeliverWake
LifeNext == Progress \/ TickClock \/ Die \/ RemoveBranch
            \/ (life.phase = "active" /\ (CIConcludes \/ IndependentUpdate \/ LoseReply) /\ UNCHANGED life)
LifeSpec == LifeInit /\ [][LifeNext]_all /\ WF_all(Progress) /\ WF_all(TickClock)
ReleasedAndWoken == <>(life.phase = "woken" /\ life.retired = {1} /\ git.refs = {} /\ life.wake = {})
UniqueRef == Cardinality(Elements(life.pushed)) = Len(life.pushed)
NoRecoveredPublication == ~(life.phase = "woken" /\ life.diedPending /\ life.outcome = "done")
NoRecoveredTimeout == ~(life.phase = "woken" /\ life.died /\ life.outcome = "deadline-expired")
NoReplacement == ~(life.phase = "woken" /\ life.deleted # {} /\ B.attempt = 2 /\ life.outcome = "done")
=============================================================================
