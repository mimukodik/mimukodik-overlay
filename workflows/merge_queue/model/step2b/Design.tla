-------------------------------- MODULE Design --------------------------------
EXTENDS Naturals, Sequences, FiniteSets

CONSTANTS Scenario, Mutation, Repo
VARIABLES lane, scan, memo, world, env, reader, unsaved, audit
vars == <<lane, scan, memo, world, env, reader, unsaved, audit>>
PRs == 1..4
HeadSHA(p) == <<Repo,p,1>>
SeqSet(q) == {q[i] : i \in DOMAIN q}
Order(ms) == SelectSeq(<<1,2,3,4>>, LAMBDA p : p \in ms)
First(ms) == Head(Order(ms))
Build(g,a,base,ms) == [gen |-> g, attempt |-> a, base |-> base, members |-> ms, retry |-> {}]
NoBuild == Build(0,0,0,{})
None == <<>>

\* Keys below include immutable payload pins. A receipt can never migrate to
\* another generation or build. Sets of receipts represent semantic effects.
Effect(op,g,b,p,data) ==
    [repo |-> Repo, op |-> op, gen |-> g, build |-> b, pr |-> p, data |-> data]
Simple(op,g) == Effect(op,g,NoBuild,0,None)
Push(g,b) == Effect("push",g,b,0,None)
Clean(g,b) == Effect("cleanup",g,b,0,None)
Squash(g,b,p) == Effect("squash",g,b,p,HeadSHA(p))
Decline(p,d) == [pr |-> p, head |-> HeadSHA(p), digest |-> d]

Idle == [tag |-> "idle"]
Reserved(ms) == [tag |-> "reserved", members |-> ms]
Building(b) == [tag |-> "building", build |-> b]
Testing(b) == [tag |-> "testing", build |-> b]
Landing(b,verified) == [tag |-> "landing", build |-> b, verified |-> verified]
Stopped(cause,ph) == [tag |-> "stopped", cause |-> cause, interrupted |-> ph]
Releasing(ms,done,declines) ==
    [tag |-> "releasing", members |-> ms, verified |-> done, declines |-> declines]
Phase == lane.phase
Core == IF Phase.tag = "stopped" THEN Phase.interrupted ELSE Phase
Wrap(ph) == IF Phase.tag = "stopped" THEN Stopped(Phase.cause,ph) ELSE ph
G == lane.gen
\* Each tag carries only the journal it can consume. Stopped keeps that
\* journal inside the interrupted phase. Testing has no outbound work.
PhaseWork(ph,q) ==
    CASE ph.tag = "idle" -> [tag |-> "idle", wake |-> q]
      [] ph.tag = "reserved" -> [tag |-> "reserved", members |-> ph.members, start |-> q]
      [] ph.tag = "building" -> [tag |-> "building", build |-> ph.build, push |-> q]
      [] ph.tag = "testing" -> ph
      [] ph.tag = "landing" -> [tag |-> "landing", build |-> ph.build, verified |-> ph.verified, squash |-> q]
      [] ph.tag = "releasing" -> [tag |-> "releasing", members |-> ph.members, verified |-> ph.verified,
                                   declines |-> ph.declines, remaining |-> q]
WithWork(ph,q) == IF ph.tag = "stopped" THEN Stopped(ph.cause,PhaseWork(ph.interrupted,q)) ELSE PhaseWork(ph,q)
Box == CASE Core.tag = "idle" -> Core.wake [] Core.tag = "reserved" -> Core.start
         [] Core.tag = "building" -> Core.push [] Core.tag = "landing" -> Core.squash
         [] Core.tag = "releasing" -> Core.remaining [] Core.tag = "testing" -> <<>>
Front == IF Box = <<>> THEN Simple("empty",G) ELSE Head(Box)
Verified == IF Core.tag = "landing" THEN Core.verified ELSE {}
GenerationLimit == IF Scenario = "deferral" THEN 2 ELSE 1
FromReserved == Scenario \in {"retry","foreign","dead","red","member","no-ci","overlap","landing-parent","landing-ci","landing-tip"}
ClearDigest == <<FALSE,TRUE,0>>
OldRefusal == Decline(1,ClearDigest)

\* The last decisive event per reviewer wins. Pending requests are separate.
ReviewHistory(p) ==
    IF p = 1 /\ Scenario \in {"review","overlap"} THEN
       CASE env.review = "changes" -> <<<<"a","approve">>,<<"b","approve">>,<<"b","changes">>>>
         [] env.review = "approved-again" -> <<<<"a","approve">>,<<"b","changes">>,<<"b","approve">>>>
         [] env.review = "dismissed" -> <<<<"a","approve">>,<<"b","changes">>,<<"b","dismissed">>>>
         [] OTHER -> <<<<"a","approve">>,<<"b","approve">>>>
    ELSE <<<<"a","approve">>>>
Latest(h,r) ==
    LET hits == {i \in DOMAIN h : h[i][1] = r}
    IN IF hits = {} THEN "none"
       ELSE h[CHOOSE i \in hits : \A j \in hits : j <= i][2]
Requests(p) == IF p # 1 THEN {} ELSE CASE env.review = "requested" -> {"team"}
                                        [] env.review = "requested-user" -> {"user"} [] OTHER -> {}
ReviewOK(p) ==
    LET h == ReviewHistory(p)
        states == {Latest(h,r) : r \in {"a","b"}}
    IN Requests(p) = {} /\ "changes" \notin states /\ "approve" \in states
Held(p) == (Scenario = "deferral" /\ p = 1 /\ env.hold = 1)
           \/ (Scenario \in {"member","overlap"} /\ p = 2 /\ env.hold = 1)
Digest(p) == <<Held(p), ReviewOK(p), IF p = 1 THEN env.title ELSE 0>>
HeadCI(p,v) ==
    CASE Scenario = "replay" -> p # 2
      [] Scenario = "version" -> p # 2 \/ v = 0
      [] Scenario = "deferral" -> p = 1
      [] OTHER -> TRUE
AdmissionLive(p) == ~Held(p) /\ (Mutation = "admit-review" \/ ReviewOK(p)) /\ p \notin world.merged

Cursor(pc) == [pc |-> pc, gen |-> 1, i |-> 1, pos |-> 1, seen |-> {}, good |-> {}]
FreshLane(ph,g,box) ==
    [phase |-> WithWork(ph,box), gen |-> g, format |-> 0,
     deferred |-> {}, artifacts |-> {}, diagnostic |-> FALSE,
     admitted |-> [p \in (IF ph.tag = "reserved" THEN ph.members ELSE {}) |-> ClearDigest]]
Init ==
    LET prior == Scenario = "replay"
        g == IF FromReserved THEN 1 ELSE 0
        ph == IF prior THEN Releasing({1},{},{OldRefusal}) ELSE
              IF FromReserved THEN Reserved(IF Scenario = "retry" THEN PRs ELSE 1..3) ELSE Idle
        initial == IF prior THEN <<Simple("release",0)>> ELSE
                   IF FromReserved THEN <<Simple("start",1)>> ELSE <<>>
    IN /\ lane = FreshLane(ph,g,initial)
       /\ scan = Cursor(IF FromReserved THEN "done" ELSE "new")
       /\ memo = {}
       /\ world = [receipts |-> {}, refs |-> {}, ci |-> {}, green |-> {},
                   merged |-> {}, base |-> 0, main |-> <<0>>, contents |-> <<0>>,
                   flight |-> None, superseded |-> {}, actual |-> {}, duplicateStarts |-> {}]
       /\ env = [version |-> 0, crash |-> FALSE, secondCrash |-> FALSE,
                 review |-> "approved", hold |-> 0, title |-> 0, expired |-> FALSE,
                 dead |-> FALSE, cold |-> FALSE, resumedDisposition |-> FALSE]
       /\ reader = None /\ unsaved = <<>>
       /\ audit = [owed |-> SeqSet(initial), released |-> {}, canceled |-> {}, subjectOK |-> TRUE,
                   versionOK |-> TRUE, reviewOK |-> TRUE, attemptOK |-> TRUE,
                   liftOK |-> TRUE, declined |-> IF prior THEN {<<0,1,HeadSHA(1)>>} ELSE {},
                   attributed |-> TRUE, admissionCI |-> TRUE]

\* All effects owed by a transition are observed independently of the physical
\* outbox write. The split-write mutant has a working uninterrupted path.
Split(add) == Mutation = "split" \/ (Mutation = "split-wake" /\ add = <<Simple("tick",G)>>)
Install(ph,remaining,add) ==
    [lane EXCEPT !.phase = WithWork(ph,IF Split(add) THEN remaining ELSE remaining \o add)]
LocalTail(add) == IF Split(add) THEN add ELSE <<>>
Owes(add) == [audit EXCEPT !.owed = @ \cup SeqSet(add)]
Current == lane.format = env.version
CanDrive == Current /\ unsaved = <<>>
PublishTail ==
    /\ Current /\ unsaved # <<>>
    /\ lane' = [lane EXCEPT !.phase = WithWork(Phase,Box \o unsaved)] /\ unsaved' = <<>>
    /\ UNCHANGED <<scan,memo,world,env,reader,audit>>

\* Admission task 1 can scan while generation 0 finishes. A resumed scan
\* reads the current lane; a later independent tick has its own task key.
BeginScan ==
    /\ scan.pc = "new" /\ Current
    /\ scan' = [scan EXCEPT !.pc = "ci", !.pos = 1, !.i = 1,
                !.seen = lane.deferred, !.good = {}]
    /\ UNCHANGED <<lane,memo,world,env,reader,unsaved,audit>>
NextPC == IF scan.i = 4 THEN "reserve" ELSE "ci"
Saved(op,subject,value) ==
    LET v == env.version
        key == <<scan.gen,IF Mutation = "version" THEN 0 ELSE v,
                 IF Mutation = "operation" THEN "read" ELSE op,
                 IF Mutation = "position" THEN scan.pos+1 ELSE subject>>
        hits == {e \in memo : e.key = key}
    IN IF hits = {} THEN [key |-> key, operation |-> op, subject |-> subject, version |-> v, value |-> value]
       ELSE CHOOSE e \in hits : TRUE
ReadAudit(e,op,subject) ==
    [audit EXCEPT !.subjectOK = @ /\ e.subject = subject /\ e.operation = op,
                  !.versionOK = @ /\ e.version = env.version]
CIRead ==
    LET p == scan.i
        subject == <<Repo,p,HeadSHA(p)>>
        e == Saved("head-ci",subject,<<HeadCI(p,env.version),FALSE,0>>)
        deferred == \E d \in scan.seen : d.pr = p
        extra == e.value[1] /\ deferred
    IN /\ scan.pc = "ci" /\ Current
       /\ memo' = memo \cup {e}
       /\ scan' = [scan EXCEPT !.pc = IF extra THEN "settings" ELSE NextPC,
                   !.pos = @+1, !.i = IF extra THEN p ELSE p+1,
                   !.good = IF e.value[1] THEN @ \cup {p} ELSE @]
       /\ audit' = ReadAudit(e,"head-ci",subject)
       /\ UNCHANGED <<lane,world,env,reader,unsaved>>
DeferralRead ==
    LET settings == scan.pc = "settings"
        op == IF settings THEN "deferred-settings" ELSE "deferred-input"
        subject == IF settings THEN <<Repo>> ELSE <<Repo,scan.i,HeadSHA(scan.i)>>
        e == Saved(op,subject,IF settings THEN <<TRUE,FALSE,0>> ELSE Digest(scan.i))
    IN /\ scan.pc \in {"settings","digest"} /\ Current
       /\ scan' = [scan EXCEPT !.pos = @+1, !.pc = IF settings THEN "digest" ELSE NextPC,
                   !.i = IF settings THEN @ ELSE @+1]
       /\ memo' = memo \cup {e} /\ audit' = ReadAudit(e,op,subject)
       /\ UNCHANGED <<lane,world,env,reader,unsaved>>
Selection == {p \in scan.good : AdmissionLive(p) /\ (env.expired \/ Decline(p,Digest(p)) \notin lane.deferred)}
Reserve ==
    LET ms == Selection
        add == IF ms = {} THEN <<>> ELSE <<Simple("start",scan.gen)>>
        ph == IF ms = {} THEN Idle ELSE Reserved(ms)
        owes == Owes(add)
    IN /\ CanDrive /\ scan.pc = "reserve" /\ Phase.tag = "idle" /\ Box = <<>>
       /\ scan.gen = G+1
       /\ lane' = IF ms = {} THEN lane ELSE [Install(ph,<<>>,add) EXCEPT !.gen = scan.gen,
                   !.artifacts = {}, !.diagnostic = FALSE, !.admitted = [p \in ms |-> Digest(p)]]
       /\ scan' = [Cursor("done") EXCEPT !.gen = scan.gen, !.pos = scan.pos]
       /\ memo' = {}
       /\ unsaved' = LocalTail(add)
       /\ audit' = [owes EXCEPT !.liftOK = @ /\
                   ((Scenario = "deferral" /\ scan.gen = 2 /\ env.hold = 2 /\
                     1 \notin world.merged /\ HeadCI(1,env.version)) => 1 \in ms),
                   !.reviewOK = @ /\ (\A p \in ms : ReviewOK(p)),
                   !.admissionCI = @ /\ (\A p \in ms : HeadCI(p,env.version))]
       /\ UNCHANGED <<world,env,reader>>

\* A delayed reader and a fresh periodic ticker may both service a head.
\* The GET and the later acknowledgement CAS are distinct from the write.
Borrow ==
    /\ CanDrive /\ reader = None /\ Box # <<>> /\ Front \notin world.receipts
    /\ reader' = Front
    /\ UNCHANGED <<lane,scan,memo,world,env,unsaved,audit>>
DropHandle ==
    /\ reader # None /\ (Box = <<>> \/ reader # Front \/ reader \in world.receipts)
    /\ reader' = None
    /\ UNCHANGED <<lane,scan,memo,world,env,unsaved,audit>>
Prefix(b,p) == {q \in b.members : q < p}
ExpectedParent(b,p) == <<b.base>> \o Order(Prefix(b,p))
ExpectedTree(b,p) == Append(ExpectedParent(b,p),p)
ObservedTip(b) == IF Scenario = "landing-tip" THEN [b EXCEPT !.base = 5] ELSE b
Green(b) ==
    CASE Mutation = "tip" -> b \in world.ci
      [] Mutation = "reuse-build" -> \E old \in world.green : [old EXCEPT !.gen = b.gen] = b
      [] OTHER -> ObservedTip(b) \in world.green
ReviewGate(p) == Mutation = "land-review" \/ ReviewOK(p)
MaySubmit(k) ==
    IF k.op # "squash" THEN TRUE
    ELSE ~Held(k.pr) /\ ReviewGate(k.pr) /\ world.base = k.build.base
         /\ world.main = ExpectedParent(k.build,k.pr)
         /\ (Mutation = "skip-inner-ci" \/ k.build \notin world.superseded)
Send(k) ==
    /\ CanDrive /\ Box # <<>> /\ k = Front /\ k.op # "release"
    /\ k \notin world.receipts /\ MaySubmit(k)
    /\ world.flight = None
    /\ world' = IF k.op = "squash" THEN [world EXCEPT !.flight = k]
                ELSE [world EXCEPT !.receipts = @ \cup {k},
                       !.refs = CASE k.op = "push" -> @ \cup {k.build}
                                  [] k.op = "cleanup" -> @ \ {k.build} [] OTHER -> @]
    /\ audit' = [audit EXCEPT !.reviewOK = @ /\ (k.op # "squash" \/ ReviewOK(k.pr))]
    /\ UNCHANGED <<lane,scan,memo,env,reader,unsaved>>
\* The remote request pins the member head. The application of the squash
\* uses the target commit and its actual contents at provider execution.
ApplySquash ==
    LET k == world.flight
    IN /\ k # None
       /\ world' = [world EXCEPT !.flight = None, !.receipts = @ \cup {k},
                    !.actual = @ \cup {[intent |-> k, parent |-> world.main,
                                       tree |-> Append(world.contents,k.pr),
                                       greenTips |-> world.green \ world.superseded]},
                    !.merged = @ \cup {k.pr}, !.main = Append(@,k.pr),
                    !.contents = Append(@,k.pr)]
       /\ UNCHANGED <<lane,scan,memo,env,reader,unsaved,audit>>
\* A second caller may already have read "absent" when the first write
\* commits. Retrying that start key returns the existing workflow identity.
DuplicateStart ==
    /\ reader # None /\ reader.op = "start" /\ reader \in world.receipts
    /\ world' = [world EXCEPT !.duplicateStarts = IF Mutation = "duplicate" THEN @ \cup {reader} ELSE @]
    /\ reader' = None
    /\ UNCHANGED <<lane,scan,memo,env,unsaved,audit>>
Deliver == /\ Box # <<>> /\ (Send(Front) \/ (reader # None /\ Send(reader)))

\* Locally assembling all four heads in the retry workload finds the last
\* one conflicts. Its retry outcome survives both published attempts.
Plan(ms) ==
    LET parked == IF Scenario = "retry" THEN ms \cap {4} ELSE {}
    IN [Build(G,0,world.base,ms \ parked) EXCEPT !.retry = parked]
EarlyPush ==
    LET b == Plan(Phase.members)
    IN /\ Mutation = "push-first" /\ CanDrive /\ Phase.tag = "reserved"
       /\ Front \in world.receipts /\ Push(G,b) \notin world.receipts
       /\ world' = [world EXCEPT !.receipts = @ \cup {Push(G,b)}, !.refs = @ \cup {b}]
       /\ UNCHANGED <<lane,scan,memo,env,reader,unsaved,audit>>
StartBuild ==
    LET b == Plan(Phase.members)
        add == <<Push(G,b)>>
    IN /\ CanDrive /\ Phase.tag = "reserved" /\ Box = <<Simple("start",G)>>
       /\ Front \in world.receipts
       /\ (Mutation # "push-first" \/ Push(G,b) \in world.receipts)
       /\ lane' = [Install(Building(b),<<>>,add) EXCEPT !.artifacts = @ \cup {b}]
       /\ unsaved' = LocalTail(add) /\ audit' = Owes(add)
       /\ UNCHANGED <<scan,memo,world,env,reader>>
AckPush ==
    /\ CanDrive /\ Core.tag = "building" /\ Box # <<>> /\ Front = Push(G,Core.build)
    /\ Front \in world.receipts /\ Core.build \in world.refs
    /\ lane' = Install(Wrap(Testing(Core.build)),<<>>,<<>>)
    /\ UNCHANGED <<scan,memo,world,env,reader,unsaved,audit>>
FinishCI ==
    /\ Scenario # "no-ci"
    /\ \E b \in world.refs \ world.ci :
       \E color \in (IF Scenario \in {"red","overlap"} THEN BOOLEAN ELSE {TRUE}) :
         /\ world' = [world EXCEPT !.ci = @ \cup {b}, !.green = IF color THEN @ \cup {ObservedTip(b)} ELSE @]
         /\ UNCHANGED <<lane,scan,memo,env,reader,unsaved,audit>>
MoveBase ==
    /\ Scenario = "retry" /\ Phase.tag = "testing" /\ world.base = 0
    /\ world' = [world EXCEPT !.base = 1, !.main = <<1>>, !.contents = <<1>>]
    /\ UNCHANGED <<lane,scan,memo,env,reader,unsaved,audit>>
Rebuild ==
    LET b == [Core.build EXCEPT !.attempt = @+1, !.base = world.base]
        add == <<Push(G,b)>>
    IN /\ CanDrive /\ ~env.dead /\ Phase.tag = "testing" /\ Core.build.base # world.base
       /\ lane' = [Install(Building(b),<<>>,add) EXCEPT !.artifacts = @ \cup {b}]
       /\ unsaved' = LocalTail(add) /\ audit' = Owes(add)
       /\ UNCHANGED <<scan,memo,world,env,reader>>
AcceptCI ==
    /\ CanDrive /\ ~env.dead /\ Phase.tag = "testing" /\ Core.build.base = world.base /\ Green(Core.build)
    /\ lane' = Install(Landing(Core.build,{}),<<>>,<<>>)
    /\ env' = [env EXCEPT !.cold = FALSE]
    /\ UNCHANGED <<scan,memo,world,reader,unsaved,audit>>

\* Assemble the ordered outbox from immutable, per-member outcomes.
Status(g,b,p,done,declines) ==
    LET refused == {d \in declines : d.pr = p}
        result == IF p \in done THEN <<"landed">> ELSE IF refused # {}
                  THEN <<"declined",(CHOOSE d \in refused : TRUE).digest>> ELSE <<"retry">>
    IN Effect("status",g,b,p,result)
ReleaseWork(b,done,declines) ==
    LET members == Order(b.members \cup b.retry)
        statuses == [i \in DOMAIN members |-> Status(G,b,members[i],done,declines)]
        attempts == SelectSeq(<<0,1>>, LAMBDA n : \E x \in lane.artifacts : x.attempt = n)
        clean == [i \in DOMAIN attempts |->
                    Clean(G,CHOOSE x \in lane.artifacts : x.attempt = attempts[i])]
    IN statuses \o clean \o <<Simple("release",G)>>
BeginRelease(b,done,declines,actualDeclines) ==
    LET add == ReleaseWork(b,done,declines)
    IN /\ lane' = Install(Releasing(b.members \cup b.retry,done,declines),<<>>,add)
       /\ unsaved' = LocalTail(add)
       /\ audit' = [Owes(add) EXCEPT !.declined = @ \cup {<<G,p,HeadSHA(p)>> : p \in actualDeclines},
                                     !.canceled = IF Front.op = "squash" /\ Front \notin world.receipts
                                                  THEN @ \cup {Front} ELSE @]
       /\ UNCHANGED <<scan,memo,world,env,reader>>
RedCI ==
    /\ CanDrive /\ ~env.dead /\ Phase.tag = "testing" /\ Core.build.base = world.base
    /\ Core.build \in world.ci /\ ~Green(Core.build)
    /\ BeginRelease(Core.build,{},{},{})
NextMember == First(Core.build.members \ Core.verified)
SelectedBuild ==
    IF Mutation = "attempt" /\ env.cold /\ Core.verified # {}
    THEN CHOOSE b \in lane.artifacts :
           \A other \in lane.artifacts : b.attempt <= other.attempt
    ELSE Core.build
LandReady ==
    CanDrive /\ ~env.dead /\ Phase.tag = "landing" /\ Box = <<>> /\ Core.verified # Core.build.members
Authorize ==
    LET p == NextMember
        b == SelectedBuild
        add == <<Squash(G,b,p)>>
    IN /\ LandReady /\ ~Held(p) /\ ReviewGate(p)
       /\ lane' = Install(Phase,<<>>,add) /\ unsaved' = LocalTail(add)
       /\ audit' = [Owes(add) EXCEPT !.attemptOK = @ /\ b = Core.build]
       /\ env' = [env EXCEPT !.cold = FALSE]
       /\ UNCHANGED <<scan,memo,world,reader>>
Reject(p) ==
    LET affected == IF Mutation = "attribution" THEN Core.build.members \ Core.verified ELSE {p}
        snapshot == Digest(p)
        declines == {Decline(q,snapshot) : q \in affected}
    IN BeginRelease(Core.build,Core.verified,declines,{p})
DeclineMember ==
    /\ LandReady /\ (Held(NextMember) \/ ~ReviewGate(NextMember))
    /\ Reject(NextMember)
DeclineUnsent ==
    /\ CanDrive /\ Core.tag = "landing" /\ Box # <<>> /\ Front.op = "squash"
    /\ Front \notin world.receipts /\ world.flight = None /\ (Held(Front.pr) \/ ~ReviewGate(Front.pr))
    /\ Reject(Front.pr)
AckSquash ==
    /\ CanDrive /\ Core.tag = "landing" /\ Box # <<>> /\ Front.op = "squash"
    /\ Front \in world.receipts /\ Front.build = Core.build
    /\ world.merged = Prefix(Core.build,Front.pr) \cup {Front.pr}
    /\ \E e \in world.actual :
          e.intent = Front /\ e.parent = ExpectedParent(Core.build,Front.pr)
                           /\ e.tree = ExpectedTree(Core.build,Front.pr)
    /\ lane' = Install(Wrap(Landing(Core.build,Core.verified \cup {Front.pr})),<<>>,<<>>)
    /\ UNCHANGED <<scan,memo,world,env,reader,unsaved,audit>>
FinishLand ==
    /\ CanDrive /\ ~env.dead /\ Phase.tag = "landing" /\ Box = <<>> /\ Core.verified = Core.build.members
    /\ BeginRelease(Core.build,Core.verified,{},{})

OwnerDies ==
    /\ Scenario \in {"dead","foreign","overlap"} /\ ~env.dead
    /\ Phase.tag \in {"building","testing","landing"}
    /\ env' = [env EXCEPT !.dead = TRUE] /\ reader' = None
    /\ UNCHANGED <<lane,scan,memo,world,unsaved,audit>>
DetectDead ==
    /\ CanDrive /\ env.dead /\ Phase.tag \in {"building","testing","landing"}
    /\ lane' = [lane EXCEPT !.phase = Stopped("inactive",Phase)]
    /\ UNCHANGED <<scan,memo,world,env,reader,unsaved,audit>>
\* Quotient the waiting interval to the first observation past the recorded
\* CI deadline. The existing one-hour wait can expire without any CI event.
TimeoutCI ==
    /\ CanDrive /\ Phase.tag = "testing" /\ Core.build \notin world.ci
    /\ Mutation # "no-deadline"
    /\ lane' = [lane EXCEPT !.phase = Stopped("ci-timeout",Phase)]
    /\ UNCHANGED <<scan,memo,world,env,reader,unsaved,audit>>
ReleaseStopped ==
    /\ CanDrive /\ Phase.tag = "stopped" /\ Box = <<>> /\ ~(Mutation = "dead" /\ Phase.cause = "inactive")
    /\ BeginRelease(Core.build,Verified,{},{})
AckOutput ==
    /\ CanDrive /\ Phase.tag = "releasing" /\ Box # <<>>
    /\ Front.op \in {"status","cleanup"} /\ Front \in world.receipts
    /\ lane' = [lane EXCEPT !.phase = WithWork(Phase,Tail(Box))]
    /\ UNCHANGED <<scan,memo,world,env,reader,unsaved,audit>>
ReleaseDeclines ==
    IF Mutation = "deferral" /\ env.resumedDisposition
    THEN {Decline(d.pr,lane.admitted[d.pr]) : d \in Phase.declines}
    ELSE Phase.declines
Release ==
    LET add == <<Simple("tick",G)>>
    IN /\ CanDrive /\ Phase.tag = "releasing" /\ Box = <<Simple("release",G)>>
       /\ ~(Mutation = "historical" /\ lane.diagnostic /\ env.dead /\ env.version = 1)
       /\ lane' = [Install(Idle,<<>>,add) EXCEPT !.deferred = {d \in @ : d.pr \notin Phase.members} \cup ReleaseDeclines]
       /\ unsaved' = LocalTail(add)
       /\ audit' = [Owes(add) EXCEPT !.released = @ \cup {Front},
                      !.attributed = @ /\ (\A d \in ReleaseDeclines : <<G,d.pr,d.head>> \in audit.declined)]
       /\ UNCHANGED <<scan,memo,world,env,reader>>
AckWake ==
    /\ CanDrive /\ Phase.tag = "idle" /\ Box = <<Simple("tick",G)>> /\ Front \in world.receipts
    /\ lane' = [lane EXCEPT !.phase = WithWork(Phase,<<>>)]
    /\ UNCHANGED <<scan,memo,world,env,reader,unsaved,audit>>

\* An independent event/tick after release has a fresh observation namespace.
NextTick ==
    /\ G < GenerationLimit /\ G = 1 /\ Phase.tag = "idle" /\ scan.pc = "done" /\ scan.gen = 1
    /\ scan' = [Cursor("new") EXCEPT !.gen = G+1]
    /\ UNCHANGED <<lane,memo,world,env,reader,unsaved,audit>>
EditHold ==
    /\ Scenario \in {"deferral","member","overlap"} /\ env.hold < 2
    /\ env' = [env EXCEPT !.hold = @+1]
    /\ UNCHANGED <<lane,scan,memo,world,reader,unsaved,audit>>
AfterReleaseInput ==
    /\ Scenario = "deferral" /\ Phase.tag = "idle" /\ G = 1 /\ lane.deferred # {}
    /\ \/ /\ ~env.expired /\ env' = [env EXCEPT !.expired = TRUE]
       \/ /\ env.title = 0 /\ env' = [env EXCEPT !.title = 1]
    /\ UNCHANGED <<lane,scan,memo,world,reader,unsaved,audit>>
EditReview ==
    /\ Scenario \in {"review","overlap"}
    /\ \E next \in (CASE env.review = "approved" -> {"changes","requested","requested-user"}
                       [] env.review = "changes" -> {"approved-again","dismissed"}
                       [] env.review \in {"requested","requested-user"} -> {"approved-again"}
                       [] OTHER -> {}) :
         env' = [env EXCEPT !.review = next]
    /\ UNCHANGED <<lane,scan,memo,world,reader,unsaved,audit>>
Diagnostic ==
    /\ Scenario = "foreign" /\ ~lane.diagnostic /\ Box # <<>>
    /\ Front.op = "squash" /\ Front.pr = 1 /\ Front \in world.receipts
    /\ lane' = [lane EXCEPT !.diagnostic = TRUE]
    /\ UNCHANGED <<scan,memo,world,env,reader,unsaved,audit>>
Crash ==
    /\ (~env.crash \/ (env.version = 1 /\ ~env.secondCrash))
    /\ env' = [env EXCEPT !.crash = TRUE, !.secondCrash = env.crash, !.cold = (Mutation = "attempt" /\ Phase.tag = "landing"),
                      !.resumedDisposition = @ \/ (Mutation = "deferral" /\ Phase.tag = "releasing")]
    /\ reader' = None /\ unsaved' = <<>>
    /\ scan' = IF scan.pc \in {"done","new"} THEN scan
               ELSE [Cursor("new") EXCEPT !.gen = scan.gen]
    /\ UNCHANGED <<lane,memo,world,audit>>
Rollout ==
    /\ env.version = 0
    /\ env' = [env EXCEPT !.version = 1, !.cold = (Mutation = "attempt" /\ Phase.tag = "landing"),
                      !.resumedDisposition = @ \/ (Mutation = "deferral" /\ Phase.tag = "releasing")]
    /\ scan' = IF scan.pc \in {"done","new"} THEN scan ELSE [Cursor("new") EXCEPT !.gen = scan.gen]
    /\ reader' = None /\ unsaved' = <<>>
    /\ UNCHANGED <<lane,memo,world,audit>>
Adopt ==
    /\ ~Current
    /\ lane' = [lane EXCEPT !.format = env.version]
    /\ UNCHANGED <<scan,memo,world,env,reader,unsaved,audit>>

\* Productive shared work can be driven by either a live task or the periodic
\* ticker. No fairness on a specific owner, crash, input edit or rollout.
Drive == BeginScan \/ CIRead \/ DeferralRead \/ Reserve \/ PublishTail \/ Deliver
         \/ ApplySquash \/ StartBuild \/ AckPush \/ AcceptCI \/ Rebuild \/ RedCI \/ Authorize
         \/ DeclineMember \/ DeclineUnsent \/ AckSquash \/ FinishLand
         \/ DetectDead \/ TimeoutCI \/ ReleaseStopped \/ AckOutput \/ Release \/ AckWake \/ Adopt \/ NextTick \/ EarlyPush
OutsideMain ==
    /\ Scenario = "landing-parent" /\ Phase.tag = "landing" /\ world.base # 5
    /\ world' = [world EXCEPT !.base = 5, !.main = Append(@,5), !.contents = Append(@,5)]
    /\ UNCHANGED <<lane,scan,memo,env,reader,unsaved,audit>>
ChangedVerdict ==
    /\ Scenario = "landing-ci" /\ Phase.tag = "landing" /\ world.flight = None
    /\ Core.build \notin world.superseded /\ Core.build \in world.green
    /\ world' = [world EXCEPT !.superseded = @ \cup {Core.build}]
    /\ UNCHANGED <<lane,scan,memo,env,reader,unsaved,audit>>
Next == OutsideMain \/ ChangedVerdict \/ Drive \/ Borrow \/ DropHandle \/ Crash \/ Rollout \/ OwnerDies \/ Diagnostic
        \/ FinishCI \/ MoveBase \/ EditHold \/ EditReview \/ AfterReleaseInput \/ DuplicateStart
Spec == Init /\ [][Next]_vars /\ WF_vars(Drive)

P1 == \A e \in world.actual :
        LET b == e.intent.build
            p == e.intent.pr
        IN /\ b \in e.greenTips /\ p \in b.members
           /\ e.parent = ExpectedParent(b,p) /\ e.tree = ExpectedTree(b,p)
P2 == audit.subjectOK
P3 == []<>(audit.owed \subseteq world.receipts \cup audit.released \cup audit.canceled)
P4 == \A g \in 0..GenerationLimit :
        (G = g /\ Phase.tag # "idle") ~> (G # g \/ Phase.tag = "idle")
P5 == audit.attributed
P6 == audit.liftOK
ReviewGateObserved == audit.reviewOK
CompatibleRead == audit.versionOK
CurrentAttempt == audit.attemptOK
PushPlanned == world.refs \subseteq lane.artifacts
AdmissionCI == audit.admissionCI
SingleStart == world.duplicateStarts = {}
PushCIForAttempt == IF Core.tag = "landing" THEN Core.build \in world.green ELSE TRUE
TypedLane ==
    /\ IF Core.tag \in {"building","testing","landing"} THEN Core.build.gen = G ELSE TRUE
    /\ CASE Core.tag = "idle" -> Box \in {<<>>,<<Simple("tick",G)>>}
      [] Core.tag = "reserved" -> Box = <<Simple("start",G)>> /\ Core.members # {}
      [] Core.tag = "building" -> Box = <<Push(G,Core.build)>> /\ Core.build \in lane.artifacts
      [] Core.tag = "testing" -> Core.build \in lane.artifacts /\ Core.build \in world.refs
      [] Core.tag = "landing" ->
           /\ PushCIForAttempt /\ Core.verified \subseteq Core.build.members
           /\ \A p \in Core.verified : Prefix(Core.build,p) \subseteq Core.verified
           /\ IF Core.verified = Core.build.members THEN Box = <<>>
              ELSE Box \in {<<>>,<<Squash(G,Core.build,NextMember)>>}
      [] Core.tag = "releasing" ->
           /\ Len(Box) > 0 /\ Box[Len(Box)] = Simple("release",G)
           /\ \A i \in 1..(Len(Box)-1) : Box[i].gen = G /\ Box[i].op \in {"status","cleanup"}
           /\ Core.verified \subseteq Core.members

\* Optional reachability searches only. The passing configs use no cut.
Restart == env.crash' # env.crash \/ env.secondCrash' # env.secondCrash
Switch == env.version' # env.version
ForeignCut == Phase.tag = "landing" /\ Core.verified = {1} /\ lane.diagnostic
              /\ Front.op = "squash" /\ Front.pr = 2 /\ Front \in world.receipts
RetryCut == Phase.tag = "landing" /\ Core.verified = {1} /\ Core.build.attempt = 1 /\ Box = <<>>
WitnessOrder ==
    CASE Scenario = "foreign" ->
             /\ (Restart => ForeignCut) /\ (Switch => (env.crash /\ ForeignCut))
             /\ ((env.dead' # env.dead) => env.version = 1)
             /\ ((2 \notin Verified /\ 2 \in Verified') => (Phase.tag = "stopped" /\ env.dead))
      [] Scenario = "retry" -> (Restart => RetryCut) /\ (Switch => (env.crash /\ RetryCut))
      [] Scenario = "replay" ->
             /\ ~Switch /\ (Restart => (scan.pc = "reserve" /\ G = 0 /\ Phase.tag = "releasing"))
             /\ ((G = 0 /\ Phase.tag' = "idle") => env.crash)
             /\ ((env.crash /\ scan.pc = "new" /\ scan.pc' = "ci") => Phase.tag = "idle")
      [] Scenario = "dispatch" ->
             ~Switch /\ (Restart => (Phase.tag = "reserved" /\ Front \notin world.receipts))
      [] Scenario = "deferral" ->
             /\ ~Switch /\ ~env.expired' /\ env.title' = 0
             /\ (Restart => (G = 1 /\ Phase.tag = "releasing" /\ Front.op = "status" /\ env.hold = 1))
             /\ ((env.hold' = 2 /\ env.hold = 1) => (G = 1 /\ Phase.tag = "idle"))
             /\ ((scan.gen = 1 /\ scan.gen' = 2) => env.hold = 2)
\* Apply the order while generating successors. TLC can check an invariant
\* on a successor before pruning it with a config-level action constraint.
WitnessNext == Next /\ WitnessOrder
Finished(g) == Simple("release",g) \in audit.released /\ Simple("tick",g) \in world.receipts
HoleReached ==
    CASE Scenario = "foreign" -> env.version = 1 /\ env.dead /\ Finished(1)
                                 /\ world.merged = {1,2} /\ world.refs = {} /\ lane.diagnostic
      [] Scenario = "retry" -> env.version = 1 /\ Finished(1) /\ world.refs = {}
                               /\ world.merged = 1..3 /\ lane.deferred = {} /\ Cardinality(lane.artifacts) = 2
      [] Scenario = "replay" -> env.crash /\ Phase.tag = "reserved" /\ Core.members = {3,4} /\ scan.pos = 7
      [] Scenario = "dispatch" -> env.crash /\ Finished(1) /\ world.merged = PRs /\ Simple("start",1) \in world.receipts
      [] Scenario = "deferral" -> env.crash /\ G = 2 /\ Phase.tag = "reserved" /\ Core.members = {1}
                                  /\ Decline(1,<<TRUE,TRUE,0>>) \in lane.deferred /\ env.hold = 2
NoHoleWitness == ~HoleReached
=============================================================================
