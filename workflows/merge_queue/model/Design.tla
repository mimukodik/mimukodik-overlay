------------------------------- MODULE Design -------------------------------
EXTENDS Naturals, Sequences, FiniteSets

CONSTANTS Repo, LandingForm, OtherWriter, Mutation
ASSUME LandingForm \in {"squash","merge"}
ASSUME OtherWriter \in {"none","divergent","prefix","head","all"}
ASSUME Mutation \in {"none","force","late-squash","duplicate","stale-ack",
    "omit-legacy","legacy-write","legacy-ack","omit-head","skip-suffix","borrow-refusal",
    "inclusive","drop-notice","key-without-head","append-notice",
    "early-read","omit-second","ids-only"}

VARIABLES lane, git, provider, other, audit
vars == <<lane,git,provider,other,audit>>

\* One admitted reservation with three fixed PR heads in FIFO order.
PRs == 1..3
Root == 0
PRHead(p) == p
Outside == 4
Recomputed == 90
Members == <<1,2,3>>
Object(id,parents,tree) == [id |-> id, parents |-> parents, tree |-> tree]
InitialGit == {Object(Root,<<>>,<<>>), Object(Outside,<<Root>>,<<Outside>>)}
              \cup {Object(PRHead(p),<<Root>>,<<p>>) : p \in PRs}
Ids(db) == {o.id : o \in db}
Get(db,id) == CHOOSE o \in db : o.id = id
Elements(s) == {s[i] : i \in DOMAIN s}
RECURSIVE Ancestors(_,_)
Ancestors(db,id) ==
    {id} \cup UNION {Ancestors(db,parent) : parent \in Elements(Get(db,id).parents)}

\* Fresh symbolic object names per attempt. The data bound to each name
\* is immutable. The provider follows both Git parent edges.
Plan(a,base) == [repo |-> Repo, generation |-> 1, attempt |-> a, base |-> base,
                 members |-> Members, form |-> LandingForm,
                 ref |-> <<Repo,"merge-train",1,a>>]
Node(b,i) == 10*b.attempt+i
Tip(b) == Node(b,Len(b.members))
FirstParent(b,i) == IF i = 1 THEN b.base ELSE Node(b,i-1)
Parents(b,i) == IF b.form = "squash" THEN <<FirstParent(b,i)>>
                ELSE <<FirstParent(b,i),PRHead(b.members[i])>>
Run(ref,sha) == [repo |-> Repo, event |-> "push", ref |-> ref, sha |-> sha, attempt |-> ref[4]]
Tested(b) == Run(b.ref,Tip(b))
Patch(b) == [repo |-> Repo, generation |-> b.generation, attempt |-> b.attempt,
             ref |-> "main", sha |-> Tip(b)]
MemberKeys(b) == {[repo |-> Repo, pr |-> b.members[i], landed |-> Node(b,i)] : i \in DOMAIN b.members}
Build(b,i) == [tag |-> "building", plan |-> b, next |-> i]
Stage(tag,b) == [tag |-> tag, plan |-> b]
Intent(b) == [tag |-> "landing", plan |-> b, owed |-> Patch(b)]
Settling(b) == [tag |-> "settling", plan |-> b, owed |-> MemberKeys(b)]
B == lane.plan

Start(context) ==
    /\ lane = Build(Plan(1,Root),1)
    /\ git = [db |-> InitialGit, main |-> Root, refs |-> {}, green |-> {}]
    /\ provider = [state |-> "ready", attempt |-> 0, closed |-> {}]
    /\ other = context
    /\ audit = [moves |-> {}, rejected |-> {}]

Init == Start([wrote |-> FALSE, lost |-> FALSE])

BuildOne ==
    LET i == lane.next
        parent == Get(git.db,FirstParent(B,i))
        o == Object(Node(B,i),Parents(B,i),Append(parent.tree,B.members[i]))
    IN /\ lane.tag = "building" /\ o.id \notin Ids(git.db)
       /\ git' = [git EXCEPT !.db = @ \cup {o}]
       /\ lane' = IF i = Len(B.members) THEN Stage("push",B) ELSE Build(B,i+1)
       /\ UNCHANGED <<provider,other,audit>>
PushTrain ==
    /\ lane.tag = "push" /\ Tip(B) \in Ids(git.db)
    /\ git' = [git EXCEPT !.refs = @ \cup {<<B.ref,Tip(B)>>}]
    /\ lane' = Stage("testing",B)
    /\ UNCHANGED <<provider,other,audit>>
CIConcludes ==
    \E r \in git.refs :
        /\ Run(r[1],r[2]) \notin git.green
        /\ git' = [git EXCEPT !.green = @ \cup {Run(r[1],r[2])}]
        /\ UNCHANGED <<lane,provider,other,audit>>
RecordGreen(context) ==
    /\ lane.tag = "testing" /\ Tested(B) \in git.green
    /\ lane' = Intent(B) /\ other' = context
    /\ UNCHANGED <<git,provider,audit>>
ObserveGreen == RecordGreen(other)

OtherCandidates ==
    CASE OtherWriter = "none" -> {}
      [] OtherWriter = "divergent" -> {Outside}
      [] OtherWriter = "prefix" -> {Node(B,i) : i \in 1..(Len(B.members)-1)}
      [] OtherWriter = "head" -> {PRHead(p) : p \in PRs}
      [] OTHER -> Ids(git.db)
IndependentUpdate ==
    /\ ~other.wrote /\ lane.tag \in {"testing","landing"}
    /\ \E dest \in OtherCandidates :
        /\ dest \in Ids(git.db) /\ dest # git.main
        /\ git.main \in Ancestors(git.db,dest)
        /\ git' = [git EXCEPT !.main = dest]
    /\ other' = [other EXCEPT !.wrote = TRUE]
    /\ UNCHANGED <<lane,provider,audit>>

Submit ==
    /\ lane.tag = "landing" /\ provider.state = "ready" /\ lane.owed = Patch(B)
    /\ (Mutation = "late-squash" => git.main = B.base)
    /\ provider' = [provider EXCEPT !.state = "pending", !.attempt = B.attempt]
    /\ UNCHANGED <<lane,git,other,audit>>
Move(b,old,new,ids) == [plan |-> b, before |-> old, after |-> new, ids |-> ids,
                        evidence |-> git.green]
ApplyPatch ==
    LET ok == Mutation = "force" \/ git.main \in Ancestors(git.db,Tip(B))
        chain == [i \in DOMAIN B.members |-> Node(B,i)]
    IN /\ lane.tag = "landing" /\ provider.state = "pending" /\ Mutation # "late-squash"
       /\ provider' = [provider EXCEPT !.state = IF ok THEN "accepted" ELSE "rejected"]
       /\ git' = IF ok THEN [git EXCEPT !.main = Tip(B)] ELSE git
       /\ audit' = [audit EXCEPT
                        !.moves = IF ok /\ git.main # Tip(B)
                                  THEN @ \cup {Move(B,git.main,Tip(B),chain)} ELSE @,
                        !.rejected = IF ok THEN @ ELSE @ \cup {Patch(B)}]
       /\ UNCHANGED <<lane,other>>
\* Swap only the publication mechanism. The provider computes the first
\* member squash on its live parent. One applied member suffices for P1.
ApplyLateSquash ==
    LET p == B.members[1]
        o == Object(Recomputed,<<git.main>>,Append(Get(git.db,git.main).tree,p))
    IN /\ Mutation = "late-squash" /\ lane.tag = "landing" /\ provider.state = "pending"
       /\ git' = [git EXCEPT !.db = @ \cup {o}, !.main = o.id]
       /\ audit' = [audit EXCEPT !.moves = @ \cup {Move(B,git.main,o.id,<<o.id>>)}]
       /\ provider' = [provider EXCEPT !.state = "accepted"]
       /\ lane' = Stage("mutation-applied",B)
       /\ UNCHANGED other

\* A lost reply does not undo provider execution or erase the lane intent.
LoseReply ==
    /\ ~other.lost /\ provider.state \in {"accepted","rejected"}
    /\ provider' = [provider EXCEPT !.state = "reply-lost"]
    /\ other' = [other EXCEPT !.lost = TRUE]
    /\ UNCHANGED <<lane,git,audit>>
Reconcile ==
    LET reached == Tip(B) \in Ancestors(git.db,git.main)
    IN /\ lane.tag = "landing" /\ provider.state \in {"accepted","rejected","reply-lost"}
       /\ provider.attempt = B.attempt
       /\ lane' = IF reached THEN Settling(B)
                   ELSE IF B.attempt = 1 THEN Build(Plan(2,git.main),1)
                   ELSE Stage("retry-later",B)
       /\ provider' = [provider EXCEPT !.state = "ready"]
       /\ UNCHANGED <<git,other,audit>>
ClosePR ==
    /\ lane.tag = "settling"
    /\ \E k \in lane.owed \ provider.closed :
          provider' = [provider EXCEPT !.closed = @ \cup {k}]
    /\ UNCHANGED <<lane,git,other,audit>>
AckPR ==
    /\ lane.tag = "settling"
    /\ \E k \in lane.owed \cap provider.closed :
          lane' = [lane EXCEPT !.owed = @ \ {k}]
    /\ UNCHANGED <<git,provider,other,audit>>
Finish ==
    /\ lane.tag = "settling" /\ lane.owed = {}
    /\ lane' = Stage("done",B)
    /\ UNCHANGED <<git,provider,other,audit>>

Drive == BuildOne \/ PushTrain \/ CIConcludes \/ ObserveGreen \/ Submit \/ ApplyPatch
         \/ ApplyLateSquash \/ Reconcile \/ ClosePR \/ AckPR \/ Finish
RefNext == Drive \/ IndependentUpdate \/ LoseReply
RefSpec == Init /\ [][RefNext]_vars /\ WF_vars(Drive)

\* The oracle reads the actual Git objects and run identities. Prefix
\* trees are recomputed from the saved base plus the admitted FIFO pins.
P1 == \A e \in audit.moves :
    /\ Tested(e.plan) \in e.evidence
    /\ \A i \in DOMAIN e.ids :
        LET actual == Get(git.db,e.ids[i])
            wantedTree == Get(git.db,e.plan.base).tree \o SubSeq(e.plan.members,1,i)
            first == IF i = 1 THEN e.plan.base ELSE e.ids[i-1]
            wantedParents == IF LandingForm = "merge" THEN <<first,PRHead(e.plan.members[i])>>
                             ELSE <<first>>
        IN /\ actual.parents = wantedParents /\ actual.tree = wantedTree
WholeTip == \A e \in audit.moves : e.after = Tip(e.plan) /\ Len(e.ids) = Len(e.plan.members)
PreservesMain == \A e \in audit.moves : e.before \in Ancestors(git.db,e.after)
ExpectedOldMain == \A e \in audit.moves : e.before = e.plan.base
AllAcknowledged == lane.tag = "done" => MemberKeys(B) \subseteq provider.closed
Settles == <>(lane.tag = "done")
NoRecoveredRebuild == ~(lane.tag = "done" /\ B.attempt = 2 /\ audit.rejected # {} /\ other.lost)

\* Two generations, two independent reconcilers. The current dispatcher
\* holds its post-CAS send in volatile state. The design persists the key.
Overlap == FALSE
EnableOverlap == TRUE
Delivery == INSTANCE Dispatch WITH Durable <- TRUE, Rolling <- Overlap, Fault <- Mutation,
             journal <- lane, clients <- provider, service <- audit
DeliverySpec == Delivery!Init /\ git = 0 /\ other = 0
                /\ [][Delivery!Next /\ UNCHANGED <<git,other>>]_vars /\ Delivery!Fair
P3Delivery == Delivery!Progress
P4Release == Delivery!Released
ExactAck == Delivery!AckSafe
OneJob == Delivery!Single
NoDeliveryRace == Delivery!NoRace
NoOldReaderRace == Delivery!NoOverlap

Choice == INSTANCE Eligibility WITH Modern <- TRUE, Fault <- Mutation, book <- lane
ChoiceSpec(initial,step) == initial /\ provider = 0 /\ git = 0 /\ other = 0 /\ audit = 0
    /\ [][step /\ UNCHANGED <<provider,git,other,audit>>]_vars
    /\ WF_vars(step /\ UNCHANGED <<provider,git,other,audit>>)
MovingSpec == ChoiceSpec(Choice!MovingInit,Choice!MovingNext)
QueueSpec == ChoiceSpec(Choice!QueueInit,Choice!QueueNext)
ExpirySpec == ChoiceSpec(Choice!ExpiryInit,Choice!ExpiryNext)
NoticeSpec == ChoiceSpec(Choice!NoticeInit,Choice!NoticeNext)
P2Head == Choice!BoundEvidence
P5Suffix == Choice!SuffixProgress
P6Boundary == Choice!ExpiryCorrect
P8Notice == Choice!Explained

MonotoneReviews == TRUE
ReversibleReviews == FALSE
Review == INSTANCE ReviewGate WITH Sandwich <- TRUE, Fault <- Mutation,
            MemberCount <- Len(Members), AppendOnly <- MonotoneReviews
ReviewInit == \E g \in Review!Starts :
    Start([wrote |-> FALSE, lost |-> FALSE, blockedAtIntent |-> FALSE, notices |-> {}, gate |-> g])
Gate == other.gate
GateChange ==
    /\ lane.tag \in {"testing","landing"} /\ provider.state \in {"ready","pending"}
    /\ \E g \in Review!Change(Gate,provider.state = "pending") :
          other' = [other EXCEPT !.gate = g]
    /\ UNCHANGED <<lane,git,provider,audit>>
GateRead ==
    /\ (lane.tag = "landing" \/ (Mutation = "early-read" /\ lane.tag = "testing"))
    /\ \E g \in Review!Read(Gate,lane.tag = "landing") :
          other' = [other EXCEPT !.gate = g]
    /\ UNCHANGED <<lane,git,provider,audit>>
ReviewNotice == Choice!NoticeFor(Gate.member, PRHead(Gate.member),"review-blocking")
RefuseReview ==
    /\ lane.tag = "landing" /\ provider.state = "ready" /\ Gate.pc = "refused"
    /\ lane' = [tag |-> "review-declined", plan |-> B, declined |-> ReviewNotice,
                 detail |-> IF ~Review!Agree(Gate) THEN "unstable reads" ELSE "blocking evidence",
                 fifo |-> SelectSeq(B.members,LAMBDA p : p # Gate.member),
                 owed |-> IF Mutation = "drop-notice" THEN {} ELSE {ReviewNotice}]
    /\ UNCHANGED <<git,provider,other,audit>>
PublishRefusal ==
    /\ lane.tag = "review-declined" /\ lane.declined \in lane.owed
    /\ other' = [other EXCEPT !.notices = Choice!PublishNotice(@,lane.declined)]
    /\ UNCHANGED <<lane,git,provider,audit>>
ReleaseRefusal ==
    /\ lane.tag = "review-declined"
    /\ (lane.owed = {} \/ \E v \in other.notices : v.body = lane.declined)
    /\ lane' = [lane EXCEPT !.tag = "released", !.owed = {}]
    /\ UNCHANGED <<git,provider,other,audit>>
Explain == RefuseReview \/ PublishRefusal \/ ReleaseRefusal
RecordReviewIntent ==
    /\ (Mutation # "early-read" \/ Gate.pc = "approved")
    /\ RecordGreen([other EXCEPT !.blockedAtIntent = Review!Blocked(Gate)])
ReviewNext == BuildOne \/ PushTrain \/ CIConcludes \/ RecordReviewIntent
    \/ Explain \/ GateRead \/ GateChange \/ (Submit /\ Gate.pc = "approved") \/ ApplyPatch
ReviewSpec == ReviewInit /\ [][ReviewNext]_vars /\ WF_vars(Explain)
Published == audit.moves # {}
P7Snapshot == Published => Gate.sampleClear
P7Ordered == Published /\ other.blockedAtIntent /\ Review!Blocked(Gate) => Gate.ordered
P7ExactCollection == Published => Gate.coherent
P7Coherent == Published => Gate.everClear
NoInFlightChange == ~(Published /\ Review!Blocked(Gate) /\ Gate.interval = "in-flight")
NoSecondReadChange == ~(Published /\ Review!Blocked(Gate) /\ Gate.interval = "second-read")
NoEarlierMemberChange == ~(Published /\ Review!Blocked(Gate) /\ Gate.interval = "later-member")
RefusalSettles == (Gate.pc = "refused" /\ lane.tag = "landing") ~> (lane.tag = "released")
P8Review == lane.tag = "released" =>
              Cardinality({v \in other.notices : v.body = ReviewNotice}) = 1
P5Review == lane.tag = "released" => lane.fifo = SelectSeq(Members,LAMBDA p : p # Gate.observed)
NoUnstableRefusal == ~(lane.tag = "released" /\ lane.detail = "unstable reads")

=============================================================================
