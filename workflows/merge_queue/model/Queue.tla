------------------------------- MODULE Queue -------------------------------
EXTENDS QueueIdentity, Sequences

CONSTANTS Workload, Keys, Recovery, DurableDispatch, ResumeTrain, CurrentErrors,
          Reap, BoundTrainCI, SavedWindowOnly
VARIABLES tick, land, lane, gh, cache, env, history
vars == <<tick, land, lane, gh, cache, env, history>>

PRs == 1..4
HeadRev(p) == <<p, "head-v1">>
First(ps) == CHOOSE p \in ps : \A q \in ps : p <= q
Scan == Workload \in {"scan", "reserve"}
VaryHold == Workload = "deferral"
CheckpointInitial == FALSE
EnableInitialCheckpoint == TRUE
NoDigests == [p \in PRs |-> <<>>]
DeferSeconds == 6 * 3600
HeldPRs == IF gh.labelEdit = 1 THEN {1} ELSE {}
\* Other hashed fields stay fixed for the observed PR and head. Equality of
\* these two fields is equality of input_digest in this workload.
InputDigest(p) == <<IF p \in HeldPRs THEN "hold" ELSE "clear",
                    IF p = 1 THEN gh.titleRevision ELSE 0>>
Manual == Workload = "manual"
Build == Workload \in {"build", "recover", "dead", "landing-parent", "landing-ci", "landing-tip"}
TickEntry == IF Scan THEN "list" ELSE IF Manual THEN "manual" ELSE "idle"
TickLocal == [pc |-> TickEntry, pos |-> 0, i |-> 1, inputs |-> {}, seen |-> {}, settings |-> FALSE,
              action |-> "none", listed |-> {}, now |-> 0, digests |-> NoDigests]
LandLocal(pc) == [pc |-> pc, pos |-> 0, attempt |-> 0, active |-> {}, checked |-> {},
                  todo |-> {}, base |-> 0, terminal |-> "retry", currentError |-> FALSE, answer |-> "none", digest |-> <<>>]
EmptyRefs == [a \in 0..1 |-> <<>>]
HeldInitially == IF Build \/ VaryHold THEN "running" ELSE IF Manual THEN "stopped"
                 ELSE IF Workload = "scan" THEN "finishing" ELSE "free"

StartingMembers == CASE Workload = "build" -> PRs
                        [] Build \/ Manual -> 1..3
                        [] Workload = "scan" \/ VaryHold -> {1}
                        [] OTHER -> {}
HeadGreen(p) == IF VaryHold THEN p = 1 ELSE p # 2 \/ Build
GreenHeads == {HeadRev(p) : p \in {q \in PRs : HeadGreen(q)}}

Init ==
    /\ tick = TickLocal
    /\ land = LandLocal(IF Build \/ VaryHold THEN "entry" ELSE "idle")
    /\ lane = [holder |-> HeldInitially, members |-> StartingMembers,
               generation |-> IF Scan \/ VaryHold THEN 0 ELSE 1, version |-> "old",
               inputs |-> IF Workload = "scan" THEN {1} ELSE {},
               inputDigest |-> [p \in PRs |-> IF Workload = "scan" /\ p = 1 THEN <<"clear",0>> ELSE <<>>],
               deferDigest |-> NoDigests, deferred |-> {}, branch |-> 2, base |-> 0, trained |-> {},
               verified |-> {}, retry |-> {}, refusals |-> {}, historical |-> FALSE, fifo |-> StartingMembers,
               refDone |-> {}, mergeDone |-> {}, intent |-> {}, owner |-> "old",
               pending |-> {}, terminal |-> IF Workload = "scan" THEN "refused" ELSE "none"]
    /\ gh \in {[main |-> 0, trees |-> [c \in 0..5 |-> <<c>>], refs |-> EmptyRefs, labelEdit |-> 0, titleRevision |-> 0, merged |-> {},
                status |-> {}, greenRuns |-> GreenHeads, greenTip |-> color] : color \in IF Build THEN {TRUE} ELSE BOOLEAN}
    /\ cache = {}
    /\ env = [now |-> 0, crashed |-> FALSE, again |-> FALSE, version |-> IF Build \/ Keys = "roll" THEN "old" ELSE "current",
              inactive |-> FALSE, readFailed |-> FALSE, statusFailed |-> FALSE]
    /\ history = [requested |-> {}, sent |-> {}, lastSource |-> <<>>, lastAsk |-> <<>>,
                  admitted |-> {}, landed |-> {}, expired |-> FALSE]

\* A task's durable cache stores an answer; src is a ghost annotation for P2.
Key(who, n, op, subject) ==
    IF Keys = "subject" \/ (Keys = "roll" /\ env.version = "current")
    THEN <<who, "inputs", op, subject>>
    ELSE <<who, IF Recovery /\ env.version = "current" THEN "versioned" ELSE "mq", n+1, op>>
Lookup(who, n, op, s) == {e \in cache : e.key = Key(who,n,op,s)}
Answer(who, n, op, s, fresh) ==
    LET hits == Lookup(who,n,op,s)
    IN IF hits = {} THEN [key |-> Key(who,n,op,s), src |-> <<op,s>>, value |-> fresh]
       ELSE CHOOSE e \in hits : TRUE
Remember(e, op, s) ==
    /\ cache' = cache \cup {e}
    /\ history' = [history EXCEPT !.lastSource = e.src, !.lastAsk = <<op,s>>]

TickRead(op,s,fresh) == Answer("tick",tick.pos,op,s,fresh)
TickGoto(pc) == [tick EXCEPT !.pc = pc, !.pos = @+1]
NextPull == IF tick.i = 4 THEN "clock" ELSE "runs"

ListPulls ==
    /\ tick.pc = "list"
    /\ LET pulls == IF VaryHold THEN PRs \ (HeldPRs \cup gh.merged) ELSE PRs
           e == TickRead("/pulls","main",pulls)
       IN /\ Remember(e,"/pulls","main")
          /\ tick' = [TickGoto("snapshot") EXCEPT !.listed = e.value]
    /\ UNCHANGED <<land,lane,gh,env>>
ReadLane ==
    /\ tick.pc = "snapshot"
    /\ tick' = [tick EXCEPT !.seen = lane.deferred, !.pc = "runs"]
    /\ UNCHANGED <<land,lane,gh,cache,env,history>>
ReadRuns ==
    LET p == tick.i
        e == TickRead("runs",HeadRev(p),HeadGreen(p))
        digest == e.value /\ p \in tick.seen
    IN /\ tick.pc = "runs" /\ p \in tick.listed
       /\ Remember(e,"runs",HeadRev(p))
       /\ tick' = [TickGoto(IF digest THEN IF tick.settings THEN "digest" ELSE "settings" ELSE NextPull) EXCEPT
                    !.i = IF digest THEN p ELSE p+1,
                    !.inputs = IF e.value THEN @ \cup {p} ELSE @]
       /\ UNCHANGED <<land,lane,gh,env>>
SkipUnlisted ==
    /\ tick.pc = "runs" /\ tick.i \notin tick.listed
    /\ tick' = [tick EXCEPT !.pc = NextPull, !.i = @+1]
    /\ UNCHANGED <<land,lane,gh,cache,env,history>>
DeferredRead ==
    LET settings == tick.pc = "settings"
        op == IF settings THEN "deferred-settings" ELSE "deferred-digest"
        s == IF settings THEN "repo" ELSE HeadRev(tick.i)
        e == TickRead(op,s,IF settings THEN TRUE ELSE InputDigest(tick.i))
    IN /\ tick.pc \in {"settings","digest"}
       /\ Remember(e,op,s)
       /\ tick' = [TickGoto(IF settings THEN "digest" ELSE NextPull) EXCEPT
                    !.i = IF settings THEN @ ELSE @+1, !.settings = tick.settings \/ settings,
                    !.digests[tick.i] = IF settings THEN @ ELSE e.value]
       /\ UNCHANGED <<land,lane,gh,env>>
ClockRead ==
    /\ tick.pc = "clock"
    /\ LET e == TickRead("clock","tick",env.now)
       IN /\ Remember(e,"clock","tick")
          /\ tick' = [TickGoto("reserve") EXCEPT !.now = e.value]
    /\ UNCHANGED <<land,lane,gh,env>>

\* The old land task can finish between any two tick steps. Its input digest
\* still matches on a new snapshot. A tick with an older snapshot has no digest.
RefusedInputs ==
    LET remaining == lane.members \ (lane.verified \cup lane.retry)
        refused == lane.refusals \cup (IF lane.terminal = "refused" THEN remaining ELSE {})
    IN refused \cap lane.inputs
ReleaseDigests(refused) == [p \in PRs |-> IF p \in refused THEN lane.inputDigest[p] ELSE lane.deferDigest[p]]
FinishOld ==
    /\ lane.holder = "finishing"
    /\ lane' = [lane EXCEPT !.holder = "free", !.deferred = @ \cup RefusedInputs,
                !.deferDigest = ReleaseDigests(RefusedInputs)]
    /\ UNCHANGED <<tick,land,gh,cache,env,history>>

CasOp == IF Manual THEN "release-stop" ELSE "tick"
CasSubject == IF Manual THEN "stopped-task" ELSE "tick"
CasHit == Lookup("tick",tick.pos,CasOp,CasSubject)
Selected == {p \in tick.inputs : p \notin lane.deferred \/ tick.digests[p] # lane.deferDigest[p]
                                  \/ tick.now >= DeferSeconds}
ChangeLane ==
    LET start == ~Manual /\ lane.holder = "free" /\ Selected # {} /\ lane.generation = 0
        clear == Manual /\ lane.holder = "stopped"
        follow == IF start THEN "land" ELSE IF clear THEN "tick" ELSE "none"
        owed == IF follow = "none" THEN {} ELSE {follow}
    IN /\ tick.pc \in {"reserve","manual"} /\ CasHit = {}
       /\ lane' = [lane EXCEPT !.holder = IF start THEN "starting" ELSE IF clear THEN "free" ELSE @,
                   !.members = IF start THEN Selected ELSE @,
                   !.fifo = IF Manual THEN @ ELSE tick.inputs,
                   !.generation = IF start THEN 1 ELSE @,
                   !.pending = IF DurableDispatch THEN @ \cup owed ELSE @]
       /\ history' = [history EXCEPT !.requested = @ \cup owed,
                       !.admitted = IF start THEN Selected ELSE @]
       /\ tick' = [tick EXCEPT !.pc = "save-cas",
                   !.action = IF Manual /\ ~clear THEN "refused" ELSE follow]
       /\ UNCHANGED <<land,gh,cache,env>>
ReturnCas ==
    LET e == TickRead(CasOp,CasSubject,tick.action)
    IN /\ (tick.pc = "save-cas" \/ (tick.pc \in {"reserve","manual"} /\ CasHit # {}))
       /\ Remember(e,CasOp,CasSubject)
       /\ tick' = [TickGoto(IF e.value \in {"tick","land"} THEN "dispatch" ELSE "done")
                   EXCEPT !.action = e.value]
       /\ UNCHANGED <<land,lane,gh,env>>
Send ==
    /\ tick.pc = "dispatch"
    /\ history' = [history EXCEPT !.sent = @ \cup {tick.action}]
    /\ tick' = [tick EXCEPT !.pc = IF tick.action = "land" THEN "save-start" ELSE "done"]
    /\ UNCHANGED <<lane,land,gh,cache,env>>
SaveStart ==
    /\ tick.pc = "save-start"
    /\ Remember(TickRead("start",lane.members,TRUE),"start",lane.members)
    /\ tick' = TickGoto("done")
    /\ UNCHANGED <<land,lane,gh,env>>
DeliverIntent ==
    \E d \in lane.pending :
       /\ lane' = [lane EXCEPT !.pending = @ \ {d}]
       /\ history' = [history EXCEPT !.sent = @ \cup {d}]
       /\ UNCHANGED <<tick,land,gh,cache,env>>
CrashTick ==
    /\ tick.pc \notin {"idle","done"} /\ ~env.crashed
    /\ (~SavedWindowOnly \/ tick.pc = "dispatch")
    /\ tick' = [TickLocal EXCEPT !.pc = "interrupted"]
    /\ env' = [env EXCEPT !.crashed = TRUE]
    /\ UNCHANGED <<lane,land,gh,cache,history>>
ResumeTick ==
    /\ tick.pc = "interrupted"
    /\ tick' = IF VaryHold THEN [TickLocal EXCEPT !.pc = "list"] ELSE TickLocal
    /\ env' = [env EXCEPT !.version = "current"]
    /\ UNCHANGED <<land,lane,gh,cache,history>>
Expire ==
    /\ Reap /\ lane.holder = "starting"
    /\ lane' = [lane EXCEPT !.holder = IF lane.members = {} THEN "free" ELSE "replacement"]
    /\ history' = [history EXCEPT !.expired = TRUE]
    /\ UNCHANGED <<tick,land,gh,env,cache>>
Claim ==
    /\ lane.holder = "starting" /\ "land" \in history.sent /\ land.pc = "idle"
    /\ lane' = [lane EXCEPT !.holder = "running", !.historical = FALSE,
                !.version = env.version, !.terminal = "none", !.inputs = {}, !.inputDigest = NoDigests]
    /\ land' = LandLocal("entry")
    /\ UNCHANGED <<tick,gh,cache,env,history>>

\* One bounded author edit and its reversal; neither depends on queue state.
EditHold ==
    /\ VaryHold /\ gh.labelEdit < 2
    /\ gh' = [gh EXCEPT !.labelEdit = @+1]
    /\ UNCHANGED <<tick,land,lane,cache,env,history>>
\* All holder input writes are in the same time bucket. After release, a
\* fresh tick may observe either side of the strict deferral-age comparison.
ReachExpiry ==
    /\ VaryHold /\ lane.holder = "free" /\ env.now = 0
    /\ env' = [env EXCEPT !.now = DeferSeconds]
    /\ UNCHANGED <<tick,land,lane,gh,cache,history>>
EditTitle ==
    /\ VaryHold /\ lane.holder = "free" /\ gh.titleRevision = 0
    /\ gh' = [gh EXCEPT !.titleRevision = 1]
    /\ UNCHANGED <<tick,land,lane,cache,env,history>>
ScheduledTick ==
    /\ VaryHold /\ tick.pc = "idle" /\ lane.holder = "free"
    /\ tick' = [TickLocal EXCEPT !.pc = "list"]
    /\ UNCHANGED <<land,lane,gh,cache,env,history>>

TickStep == ResumeTick \/ ListPulls \/ ReadLane \/ ReadRuns \/ SkipUnlisted \/ DeferredRead \/ ClockRead
            \/ ChangeLane \/ ReturnCas \/ Send \/ SaveStart

\* The bounded build may lose its last member to a merge conflict. A completed
\* ref intent is keyed by branch alone; a merge intent also pins the parents.
LandGoto(pc) == [land EXCEPT !.pc = pc]
LandRead(op,s,v) == Answer("land",land.pos,op,s,v)
Branch == land.attempt
BuildScope == <<Branch,land.active>>
Partial == gh.merged # {} /\ lane.trained \ gh.merged # {}
SkipResumedSuffix == FALSE
DropRunnableSuffix == FALSE
LandEntry ==
    /\ land.pc = "entry"
    /\ land' = IF lane.holder # "running" THEN
                   LandGoto(IF lane.terminal # "none" /\ (lane.verified # {} \/ lane.owner = "recovery") THEN "wake" ELSE "done")
               ELSE IF Recovery /\ env.version # lane.version THEN LandGoto("takeover")
               ELSE IF lane.terminal # "none" THEN [land EXCEPT !.pc = "complete", !.terminal = lane.terminal]
               ELSE IF SkipResumedSuffix /\ env.crashed /\ Partial
                    THEN [land EXCEPT !.pc = "complete", !.terminal = "retry"]
               ELSE IF ResumeTrain /\ lane.intent # {} /\ lane.branch < 2
                    THEN [land EXCEPT !.pc = "precheck", !.active = lane.trained,
                          !.attempt = lane.branch, !.base = lane.base]
               ELSE [land EXCEPT !.pc = "members", !.active = lane.members,
                     !.todo = lane.members, !.checked = lane.members]
    /\ UNCHANGED <<tick,lane,gh,cache,env,history>>

CheckMember ==
    LET p == First(land.todo)
        subject == <<Branch,land.checked,HeadRev(p)>>
        result == IF p \in gh.merged THEN "merged" ELSE IF p \in HeldPRs THEN "withdrawn"
                  ELSE IF HeadGreen(p) THEN "ok" ELSE "red"
        e == LandRead("member-check",subject,<<result,InputDigest(p)>>)
    IN /\ land.pc = "members" /\ land.todo # {}
       /\ Remember(e,"member-check",subject)
       /\ land' = [land EXCEPT !.pos = @+1, !.answer = e.value[1], !.digest = e.value[2], !.pc = "record-inputs"]
       /\ UNCHANGED <<tick,lane,gh,env>>
AfterInitial ==
    LET p == First(land.todo)
        remaining == land.todo \ {p}
        active == IF land.answer = "ok" THEN land.active ELSE land.active \ {p}
    IN [land EXCEPT !.active = active, !.todo = remaining,
        !.pc = IF remaining # {} THEN "members" ELSE IF active = {} THEN "complete" ELSE "main"]
InitialSubject == <<Branch,land.checked,HeadRev(First(land.todo))>>
RecordInputs ==
    LET p == First(land.todo)
        saved == CheckpointInitial /\ Lookup("land",land.pos,"initial-check",InitialSubject) # {}
    IN /\ land.pc = "record-inputs"
       /\ land' = IF CheckpointInitial /\ ~saved THEN LandGoto("save-initial") ELSE AfterInitial
       /\ lane' = IF saved THEN lane ELSE [lane EXCEPT !.inputs = @ \cup {p},
                   !.inputDigest[p] = land.digest,
                   !.refusals = IF land.answer \in {"red","withdrawn"} THEN @ \cup {p} ELSE @]
       /\ UNCHANGED <<tick,gh,cache,env,history>>
SaveInitial ==
    /\ land.pc = "save-initial"
    /\ Remember(LandRead("initial-check",InitialSubject,land.answer),"initial-check",InitialSubject)
    /\ land' = AfterInitial
    /\ UNCHANGED <<tick,lane,gh,env>>
ReadMain ==
    LET e == LandRead("GET:main",BuildScope,gh.main)
    IN /\ land.pc = "main"
       /\ Remember(e,"GET:main",BuildScope)
       /\ land' = [land EXCEPT !.pc = "ref", !.base = e.value, !.pos = @+1,
                   !.todo = land.active]
       /\ UNCHANGED <<tick,lane,gh,env>>
CreateRef ==
    /\ land.pc = "ref" /\ Branch \notin lane.refDone
    /\ gh.refs[Branch] = <<>>
    /\ gh' = [gh EXCEPT !.refs[Branch] = <<land.base>>]
    /\ UNCHANGED <<tick,land,lane,cache,env,history>>
ConfirmRef ==
    /\ land.pc = "ref" /\ (Branch \in lane.refDone \/ gh.refs[Branch] = <<land.base>>)
    /\ lane' = [lane EXCEPT !.refDone = @ \cup {Branch}]
    /\ land' = LandGoto("merge")
    /\ UNCHANGED <<tick,gh,cache,env,history>>

Prefix(p) == SelectSeq(<<1,2,3,4>>, LAMBDA q : q \in land.active /\ q < p)
Parent(p) == <<land.base>> \o Prefix(p)
MergeId(p) == <<Branch,Parent(p),HeadRev(p)>>
Conflict(p) == Workload = "build" /\ p = 4 /\ Prefix(p) # <<>>
MergeHead ==
    LET p == First(land.todo)
    IN /\ land.pc = "merge" /\ gh.refs[Branch] = Parent(p) /\ ~Conflict(p)
       /\ gh' = [gh EXCEPT !.refs[Branch] = Append(@,p)]
       /\ UNCHANGED <<tick,land,lane,cache,env,history>>
ConfirmMerge ==
    LET p == First(land.todo)
        rest == land.todo \ {p}
    IN /\ land.pc = "merge"
       /\ (MergeId(p) \in lane.mergeDone \/ gh.refs[Branch] = Append(Parent(p),p))
       /\ lane' = [lane EXCEPT !.mergeDone = @ \cup {MergeId(p)}]
       /\ land' = [land EXCEPT !.pc = IF rest = {} THEN "publish" ELSE "merge",
                   !.todo = rest]
       /\ UNCHANGED <<tick,gh,cache,env,history>>
MemberConflict ==
    LET p == First(land.todo)
        active == land.active \ {p}
    IN /\ land.pc = "merge" /\ Conflict(p) /\ gh.refs[Branch] = Parent(p)
       /\ lane' = [lane EXCEPT !.retry = @ \cup {p}]
       /\ land' = [land EXCEPT !.pc = IF Branch = 0 THEN "members" ELSE "complete",
                   !.attempt = 1, !.todo = active, !.active = active, !.checked = active]
       /\ UNCHANGED <<tick,gh,cache,env,history>>
ExistingMerge ==
    LET p == First(land.todo)
        retry == Keys = "roll" /\ env.version = "current" /\ lane.branch = Branch
                 /\ lane.base # land.base /\ Partial /\ lane.verified # {}
    IN /\ land.pc = "merge" /\ MergeId(p) \notin lane.mergeDone
       /\ gh.refs[Branch] \notin {Parent(p),Append(Parent(p),p),<<>>}
       /\ land' = [land EXCEPT !.pc = "complete",
                   !.terminal = IF retry THEN "retry" ELSE "refused"]
       /\ UNCHANGED <<tick,lane,gh,cache,env,history>>
\* Commit IDs 1..4 name the unique squash of each pinned PR head. 0 and
\* 5 name the initial and external main commits. A tree is ordered content.
OrderedPrefix(t,p) == SelectSeq(<<1,2,3,4>>, LAMBDA q : q \in t[3] /\ q < p)
PinnedParent(t,p) == LET prior == OrderedPrefix(t,p)
                     IN IF prior = <<>> THEN t[1] ELSE prior[Len(prior)]
PinnedTree(t,p) == gh.trees[t[1]] \o Append(OrderedPrefix(t,p),p)
ReportedTip(t) == IF Workload = "landing-tip" THEN [t EXCEPT ![1] = 5] ELSE t
SkipInnerCI == FALSE
Enabled == TRUE
PublishTrain ==
    /\ land.pc = "publish"
    /\ lane' = [lane EXCEPT !.branch = Branch, !.base = land.base, !.trained = land.active]
    /\ gh' = [gh EXCEPT !.greenRuns = IF gh.greenTip
                        THEN @ \cup {ReportedTip(<<land.base,Branch,land.active>>)} ELSE @]
    /\ land' = LandGoto("test")
    /\ UNCHANGED <<tick,cache,env,history>>

\* Evidence is indexed by the tested integrated tree (base, branch and ordered
\* member set). The CI service can report a different tree if queried for it.
Tree == <<lane.base,lane.branch,lane.trained>>
QueryTree == IF BoundTrainCI THEN ReportedTip(Tree) ELSE HeadRev(4)
SquashSubject == <<Tree,HeadRev(First(land.todo))>>
SquashHit == Lookup("land",land.pos,"merge-attempt",SquashSubject)
TrainGate ==
    LET op == IF land.pc = "test" THEN "observe-ci" ELSE "precheck"
        e == LandRead(op,Tree,QueryTree \in gh.greenRuns)
    IN /\ land.pc \in {"test","precheck"} /\ ~(VaryHold /\ land.pc = "precheck")
       /\ Remember(e,op,Tree)
       /\ land' = [land EXCEPT !.pos = @+1,
                   !.pc = IF ~e.value THEN "complete" ELSE
                            IF land.pc = "test" THEN "precheck" ELSE "merge-check",
                   !.todo = IF land.pc = "precheck" THEN lane.trained ELSE @]
       /\ UNCHANGED <<tick,lane,gh,env>>
\* With mutable member inputs, expose the journal write INSIDE the precheck
\* checkpoint. This workload has one member. A cache hit skips the body.
PrecheckMember ==
    LET p == First(lane.trained)
    IN /\ VaryHold /\ land.pc = "precheck" /\ Lookup("land",land.pos,"precheck",Tree) = {}
       /\ lane' = [lane EXCEPT !.inputs = @ \cup {p}, !.inputDigest[p] = InputDigest(p)]
       /\ land' = [land EXCEPT !.pc = "save-precheck",
                   !.answer = IF p \in HeldPRs THEN "withdrawn"
                              ELSE IF QueryTree \in gh.greenRuns THEN "ok" ELSE "red"]
       /\ UNCHANGED <<tick,gh,cache,env,history>>
ReturnPrecheck ==
    LET e == LandRead("precheck",Tree,land.answer)
    IN /\ VaryHold
       /\ (land.pc = "save-precheck" \/
           (land.pc = "precheck" /\ Lookup("land",land.pos,"precheck",Tree) # {}))
       /\ Remember(e,"precheck",Tree)
       /\ land' = [land EXCEPT !.pos = @+1, !.todo = lane.trained,
                   !.pc = CASE e.value = "ok" -> "merge-check"
                            [] e.value = "withdrawn" -> "member-changed"
                            [] OTHER -> "complete"]
       /\ UNCHANGED <<tick,lane,gh,env>>
FinishChangedMember ==
    /\ land.pc = "member-changed" /\ lane.trained = {First(land.todo)}
    /\ lane' = [lane EXCEPT !.refusals = @ \cup land.todo, !.terminal = "withdrawn"]
    /\ land' = [land EXCEPT !.active = {}, !.terminal = "withdrawn", !.pc = "complete"]
    /\ UNCHANGED <<tick,gh,cache,env,history>>
MergeCheck ==
    /\ land.pc = "merge-check" /\ SquashHit = {} /\ First(land.todo) \notin lane.verified
    /\ LET p == First(land.todo)
           prefix == Prefix(p)
           parent == IF prefix = <<>> THEN lane.base ELSE prefix[Len(prefix)]
       IN land' = LandGoto(IF p \in gh.merged /\ p \in lane.intent THEN "verify"
                           ELSE IF (SkipInnerCI \/ QueryTree \in gh.greenRuns) /\ gh.main = parent
                           THEN "plan" ELSE "complete")
    /\ UNCHANGED <<tick,lane,gh,cache,env,history>>
PriorSquash ==
    /\ land.pc = "merge-check"
    /\ (SquashHit # {} \/ First(land.todo) \in lane.verified)
    /\ land' = LandGoto("save-squash")
    /\ UNCHANGED <<tick,lane,gh,cache,env,history>>
PlanSquash ==
    LET p == First(land.todo)
    IN /\ land.pc = "plan"
       /\ lane' = [lane EXCEPT !.intent = @ \cup {p}]
       /\ land' = LandGoto(IF p \in gh.merged THEN "verify" ELSE "squash")
       /\ UNCHANGED <<tick,gh,cache,env,history>>
Squash ==
    LET p == First(land.todo)
    IN /\ land.pc = "squash" /\ p \in lane.intent
       /\ gh' = [gh EXCEPT !.merged = @ \cup {p}, !.main = p,
                         !.trees[p] = Append(gh.trees[gh.main],p)]
       /\ history' = [history EXCEPT !.landed = @ \cup {[pr |-> p, tip |-> Tree, parent |-> gh.main,
                         tree |-> Append(gh.trees[gh.main],p),
                         greenTips |-> {t \in gh.greenRuns : Len(t) = 3}]}]
       /\ land' = LandGoto("verify")
       /\ UNCHANGED <<tick,lane,cache,env>>
MatchingSquash(p) == \E e \in history.landed :
    e.pr = p /\ e.tip = Tree /\ e.parent = PinnedParent(Tree,p) /\ e.tree = PinnedTree(Tree,p)
Verify ==
    LET p == First(land.todo)
    IN /\ land.pc = "verify" /\ p \in gh.merged /\ MatchingSquash(p)
       /\ lane' = [lane EXCEPT !.verified = @ \cup {p}]
       /\ land' = LandGoto("save-squash")
       /\ UNCHANGED <<tick,gh,cache,env,history>>
SaveSquash ==
    LET s == SquashSubject
        rest == land.todo \ {First(land.todo)}
        e == LandRead("merge-attempt",s,"landed")
    IN /\ land.pc = "save-squash"
       /\ Remember(e,"merge-attempt",s)
       /\ land' = [land EXCEPT !.pos = @+1,
                   !.todo = rest, !.pc = IF rest = {} THEN "complete" ELSE "merge-check"]
       /\ UNCHANGED <<tick,lane,gh,env>>

\* One transient storage read can fail inside Journal.finish. Its retry writes
\* the diagnostic alongside the terminal record, including on a verified merge.
StorageFailure ==
    /\ land.pc \in {"verify","complete"} /\ ~env.readFailed /\ Workload = "recover"
    /\ (land.pc # "complete" \/ (lane.intent \cap gh.merged) \subseteq lane.verified)
    /\ env' = [env EXCEPT !.readFailed = TRUE]
    /\ land' = LandGoto(IF land.pc = "verify" THEN "retry-verify" ELSE "retry-complete")
    /\ UNCHANGED <<tick,lane,gh,cache,history>>
RetryFinish ==
    /\ land.pc \in {"retry-verify","retry-complete"}
    /\ lane' = [lane EXCEPT !.historical = TRUE,
                !.verified = IF land.pc = "retry-verify" THEN @ \cup {First(land.todo)} ELSE @,
                !.terminal = IF land.pc = "retry-complete" THEN land.terminal ELSE @]
    /\ land' = IF land.pc = "retry-verify" THEN
                   LandGoto("save-squash")
               ELSE LandGoto("status")
    /\ history' = [history EXCEPT !.requested = IF land.pc = "retry-complete" THEN @ \cup {"release"} ELSE @]
    /\ UNCHANGED <<tick,gh,env,cache>>
ReconcileSquash ==
    \E p \in (lane.intent \cap gh.merged) \ lane.verified :
       /\ land.pc = "complete"
       /\ lane' = [lane EXCEPT !.verified = @ \cup {p}]
       /\ UNCHANGED <<tick,land,gh,cache,env,history>>
Complete ==
    /\ land.pc = "complete" /\ (lane.intent \cap gh.merged) \subseteq lane.verified
    /\ lane' = [lane EXCEPT !.terminal = land.terminal]
    /\ land' = LandGoto("status")
    /\ history' = [history EXCEPT !.requested = @ \cup {"release"}]
    /\ UNCHANGED <<tick,gh,cache,env>>
PostStatus ==
    /\ land.pc = "status"
    /\ gh' = [gh EXCEPT !.status = lane.members]
    /\ land' = LandGoto("cleanup")
    /\ UNCHANGED <<tick,lane,cache,env,history>>
StatusError ==
    /\ land.pc = "status" /\ Workload = "recover" /\ ~env.statusFailed
    /\ land' = [land EXCEPT !.pc = "cleanup", !.currentError = TRUE]
    /\ env' = [env EXCEPT !.statusFailed = TRUE]
    /\ UNCHANGED <<tick,lane,gh,cache,history>>
CleanRef ==
    \E a \in 0..1 :
       /\ land.pc = "cleanup" /\ gh.refs[a] # <<>>
       /\ gh' = [gh EXCEPT !.refs[a] = <<>>]
       /\ UNCHANGED <<tick,land,lane,cache,env,history>>
ReadyRelease ==
    /\ land.pc = "cleanup" /\ gh.refs = EmptyRefs
    /\ land' = LandGoto("release")
    /\ UNCHANGED <<tick,lane,gh,cache,env,history>>

Release ==
    LET rollover == lane.owner = "recovery"
        blocked == rollover /\ (land.currentError \/ (lane.historical /\ ~CurrentErrors))
        refused == IF rollover THEN {} ELSE RefusedInputs
        wake == rollover \/ lane.verified # {}
    IN /\ land.pc = "release"
       /\ lane' = IF blocked THEN lane ELSE
                  [lane EXCEPT !.holder = "free",
                   !.fifo = IF rollover \/ (DropRunnableSuffix /\ SkipResumedSuffix /\ env.crashed /\ Partial)
                               THEN @ \ lane.members ELSE @ \ lane.verified,
                   !.deferred = IF rollover THEN @ \ lane.members ELSE @ \cup refused,
                   !.deferDigest = ReleaseDigests(refused),
                   !.pending = IF DurableDispatch /\ wake THEN @ \cup {"tick"} ELSE @]
       /\ land' = LandGoto(IF blocked THEN "failed" ELSE IF wake THEN "wake" ELSE "done")
       /\ history' = [history EXCEPT !.requested = IF wake /\ ~blocked THEN @ \cup {"tick"} ELSE @,
                       !.sent = IF blocked THEN @ ELSE @ \cup {"release"}]
       /\ UNCHANGED <<tick,gh,cache,env>>
Wake ==
    /\ land.pc = "wake"
    /\ history' = [history EXCEPT !.sent = @ \cup {"tick"}]
    /\ land' = LandGoto("done")
    /\ UNCHANGED <<tick,lane,gh,cache,env>>

\* Crash/restart discards only the invocation's local variables. The cold
\* rollout changes the namespace, leaving every old checkpoint intact.
CrashLand ==
    /\ land.pc \notin {"idle","done","failed","dead","interrupted"} /\ ~SavedWindowOnly
    /\ (~env.crashed \/ (Build /\ env.version = "current" /\ ~env.again))
    /\ env' = [env EXCEPT !.again = env.crashed, !.crashed = TRUE, !.inactive = TRUE]
    /\ land' = LandLocal("interrupted")
    /\ UNCHANGED <<tick,lane,gh,cache,history>>
ResumeLand ==
    /\ land.pc = "interrupted"
    /\ env' = [env EXCEPT !.version = "current", !.inactive = FALSE]
    /\ land' = LandLocal("entry")
    /\ UNCHANGED <<tick,lane,gh,cache,history>>
ForeignTick ==
    /\ land.pc = "interrupted" /\ env.inactive /\ Recovery
    /\ lane.holder = "running" /\ lane.version # "current"
    /\ lane' = [lane EXCEPT !.owner = "recovery", !.holder = "running"]
    /\ land' = LandLocal("complete")
    /\ env' = [env EXCEPT !.version = "current", !.inactive = FALSE]
    /\ UNCHANGED <<tick,gh,cache,history>>
Takeover ==
    /\ land.pc = "takeover" /\ Recovery
    /\ lane' = [lane EXCEPT !.owner = "recovery", !.holder = "running"]
    /\ land' = LandGoto("complete")
    /\ UNCHANGED <<tick,gh,cache,env,history>>
RecoveryTick ==
    /\ land.pc = "failed" /\ Recovery /\ lane.holder = "running" /\ lane.version # env.version
    /\ land' = LandLocal("takeover")
    /\ UNCHANGED <<tick,lane,gh,cache,env,history>>
OtherTick ==
    /\ Build /\ lane.holder = "running" /\ lane.fifo # (lane.members \ gh.merged)
    /\ lane' = [lane EXCEPT !.fifo = lane.members \ gh.merged]
    /\ UNCHANGED <<tick,land,gh,cache,env,history>>
OwnerEnds ==
    /\ Workload = "dead" /\ land.pc \notin {"dead","done"} /\ lane.holder = "running"
    /\ land' = LandGoto("dead")
    /\ env' = [env EXCEPT !.inactive = TRUE]
    /\ UNCHANGED <<tick,lane,gh,cache,history>>
MarkStopped ==
    /\ Workload = "dead" /\ env.inactive /\ lane.holder = "running"
    /\ lane' = [lane EXCEPT !.holder = "stopped"]
    /\ UNCHANGED <<tick,land,gh,cache,env,history>>

LandStep == ResumeLand \/ LandEntry \/ CheckMember \/ RecordInputs \/ SaveInitial \/ ReadMain \/ CreateRef \/ ConfirmRef
            \/ MergeHead \/ ConfirmMerge \/ MemberConflict \/ ExistingMerge
            \/ PublishTrain \/ TrainGate \/ PrecheckMember \/ ReturnPrecheck \/ FinishChangedMember \/ MergeCheck \/ PriorSquash \/ PlanSquash \/ Squash \/ Verify
            \/ SaveSquash \/ RetryFinish \/ ReconcileSquash \/ Complete \/ PostStatus \/ CleanRef
            \/ ReadyRelease \/ Release \/ Wake \/ Takeover
OutsideMain ==
    /\ Workload = "landing-parent" /\ land.pc \in {"test","precheck","merge-check","plan","squash"}
    /\ gh.main # 5 /\ gh.trees[5] = <<5>>
    /\ gh' = [gh EXCEPT !.main = 5, !.trees[5] = Append(gh.trees[gh.main],5)]
    /\ UNCHANGED <<tick,land,lane,cache,env,history>>
ChangedVerdict ==
    /\ Workload = "landing-ci" /\ land.pc = "merge-check" /\ Tree \in gh.greenRuns
    /\ gh' = [gh EXCEPT !.greenRuns = @ \ {Tree}]
    /\ UNCHANGED <<tick,land,lane,cache,env,history>>
Next == OutsideMain \/ ChangedVerdict \/ TickStep \/ LandStep \/ FinishOld \/ DeliverIntent \/ Claim \/ Expire
        \/ CrashTick \/ CrashLand \/ OtherTick \/ StorageFailure \/ StatusError
        \/ EditHold \/ EditTitle \/ ReachExpiry \/ ScheduledTick \/ OwnerEnds \/ MarkStopped \/ ForeignTick \/ RecoveryTick

Spec == Init /\ [][Next]_vars /\ WF_vars(TickStep) /\ WF_vars(LandStep)
        /\ WF_vars(FinishOld) /\ WF_vars(Claim) /\ WF_vars(Expire)
        /\ WF_vars(DeliverIntent) /\ WF_vars(MarkStopped) /\ WF_vars(RecoveryTick)
P1 == \A e \in history.landed :
    /\ e.tip \in e.greenTips /\ e.pr \in e.tip[3]
    /\ e.parent = PinnedParent(e.tip,e.pr) /\ e.tree = PinnedTree(e.tip,e.pr)
P2 == history.lastSource = history.lastAsk
P3 == \A d \in {"land","tick","release"} : (d \in history.requested) ~> (d \in history.sent)
Reserved == lane.holder \in {"finishing","starting","running","stopped"}
P4 == Reserved ~> ~Reserved
P5 == lane.deferred \cap {2,3} = {}
\* Observe actual selection on the first fresh, pre-expiry tick after release.
P6 == (tick.pc = "save-cas" /\ gh.labelEdit = 2 /\ 1 \in tick.inputs
       /\ 1 \in tick.seen /\ tick.digests[1] \in {<<"clear",0>>,<<"clear",1>>}) => 1 \in history.admitted
\* Optional schedule cuts for the rollout instant named in a reproduction.
VerifiedPrefixCut == IF ~env.crashed /\ env'.crashed
                     THEN lane.verified # {} /\ Partial ELSE TRUE
ForeignEffectsCut == IF ~env.crashed /\ env'.crashed
                     THEN lane.historical /\ (gh.merged \ lane.verified # {}) ELSE TRUE
BeforeBackstop == IF lane.holder # "replacement" /\ lane'.holder = "replacement"
                  THEN tick.pc = "done" ELSE TRUE
\* Extra reachability probe extends the P2 witness through actual lane admission.
Admission == 2 \notin history.admitted

\* Re-entry after the prior prefix is verified. The next free-lane tick
\* services the actual retained FIFO, in increasing order in this fixture.
SuffixCut == IF ~env.crashed /\ env'.crashed THEN lane.verified = {1} /\ Partial ELSE TRUE
NextSurvivor ==
    LET pool == (lane.fifo \ lane.deferred) \ history.admitted
    IN /\ lane.holder = "free" /\ env.crashed /\ pool # {}
       /\ history' = [history EXCEPT !.admitted = @ \cup {First(pool)}]
       /\ UNCHANGED <<tick,land,lane,gh,env,cache>>
SuffixRun == Init /\ [][(Next /\ SuffixCut) \/ NextSurvivor]_vars
             /\ WF_vars(LandStep) /\ WF_vars(NextSurvivor)
ReleasedSuffix == lane.holder = "free" /\ env.crashed /\ {2,3} \subseteq (lane.trained \ gh.merged)
NoSkippedAttempt == ~ReleasedSuffix
EventuallySelected == ReleasedSuffix ~> ({2,3} \subseteq history.admitted)

\* Replay the original queue's cache lookup and provenance audit on two
\* revisions of one PR. A fresh read of the second head would be red.
HeadReplayInit == /\ tick = "first" /\ gh = 1 /\ cache = {} /\ land = 0 /\ lane = 0
                  /\ env = [version |-> "current"] /\ history = [lastSource |-> 0, lastAsk |-> 0]
HeadRead ==
    LET subject == <<1,gh>>
        e == Answer("tick",4,"runs",subject,gh = 1)
    IN /\ tick \in {"first","again"} /\ Remember(e,"runs",subject)
       /\ tick' = IF tick = "first" THEN "resume" ELSE "decided"
       /\ UNCHANGED <<gh,land,lane,env>>
HeadReplayNext == HeadRead \/ (/\ tick = "resume" /\ gh' \in {1,2} /\ tick' = "again"
                               /\ UNCHANGED <<land,lane,cache,env,history>>)
HeadReplaySpec == HeadReplayInit /\ [][HeadReplayNext]_vars

\* Two generations, two independent reconcilers. The current dispatcher
\* holds its post-CAS send in volatile state. The design persists the key.
Overlap == FALSE
EnableOverlap == TRUE
Delivery == INSTANCE Dispatch WITH Repository <- "current-repo", Durable <- DurableDispatch, Rolling <- Overlap, Fault <- Workload,
             journal <- lane, clients <- tick, service <- history
DeliverySpec == Delivery!Init /\ land = 0 /\ gh = 0 /\ cache = 0 /\ env = 0
                /\ [][Delivery!Next /\ UNCHANGED <<land,gh,cache,env>>]_vars /\ Delivery!Fair
P3Delivery == Delivery!Progress
P4Release == Delivery!Released
ExactAck == Delivery!AckSafe
OneJob == Delivery!Single

Choice == INSTANCE Eligibility WITH Modern <- FALSE, Fault <- Workload, book <- lane
ChoiceSpec(initial,step) == initial /\ tick = 0 /\ land = 0 /\ gh = 0 /\ cache = 0 /\ env = 0 /\ history = 0
    /\ [][step /\ UNCHANGED <<tick,land,gh,cache,env,history>>]_vars
    /\ WF_vars(step /\ UNCHANGED <<tick,land,gh,cache,env,history>>)
QueueSpec == ChoiceSpec(Choice!QueueInit,Choice!QueueNext)
ExpirySpec == ChoiceSpec(Choice!ExpiryInit,Choice!ExpiryNext)
Messages == INSTANCE Marker WITH Repository <- "current-repo", Fault <- Workload, EnabledNotices <- FALSE, book <- lane
NoticeSpec == ChoiceSpec(Messages!Init,Messages!Next)
P5Suffix == Choice!SuffixProgress
NoOmission == Choice!NoSkippedSuffix
P6Boundary == Choice!ExpiryCorrect
P8Notice == Messages!Explained
AccurateNotice == Messages!Correct
NoDuplicateMarkers == Messages!NoDuplicates
NoTimeoutDuplicate == Messages!NoTimeoutDuplicate

CurrentReview == INSTANCE ReviewGate WITH Sandwich <- FALSE, Fault <- Workload,
                   MemberCount <- 1, AppendOnly <- TRUE, FreshReads <- TRUE
ReviewInit == tick \in CurrentReview!Starts /\ land = "read" /\ lane = 0 /\ gh = 0
              /\ env = 0 /\ cache = 0 /\ history = 0
ReviewNext ==
    /\ UNCHANGED <<lane,gh,env,cache,history>>
    /\ \/ /\ land # "applied"
          /\ tick' \in CurrentReview!Change(tick,land = "pending") /\ UNCHANGED land
       \/ /\ land = "read" /\ tick' \in CurrentReview!Read(tick,FALSE) /\ UNCHANGED land
       \/ /\ land = "read" /\ tick.pc = "approved" /\ land' = "intent" /\ UNCHANGED tick
       \/ /\ land = "intent" /\ land' = "pending" /\ UNCHANGED tick
       \/ /\ land = "pending" /\ land' = "applied" /\ UNCHANGED tick
ReviewSpec == ReviewInit /\ [][ReviewNext]_vars
P7Coherent == land = "applied" => tick.everClear
P7FirstRead == land = "applied" => tick.sampleClear \/ tick.changedSince

=============================================================================
