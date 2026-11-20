----------------------------- MODULE Dispatch ------------------------------
EXTENDS QueueIdentity, FiniteSets
CONSTANTS Durable, Rolling, Fault, Repository
VARIABLES journal, clients, service
state == <<journal,clients,service>>
Actors == 1..2
Jobs == {"start","wake"}
Key(g,kind) == DeliveryId(Repository,g,kind)
Keys == {Key(g,kind) : g \in 1..2, kind \in Jobs}
Idle == [pc |-> "idle", key |-> <<0,"">>, rev |-> 0]
Old(w) == Rolling /\ w = 1
Legacy == [format |-> 1, rev |-> 1, gen |-> 1, phase |-> "reserved"]
Record(g,phase,rev,owed) == [format |-> 2, gen |-> g, phase |-> phase, rev |-> rev, owed |-> owed]
S(g) == Key(g,"start")
W(g) == Key(g,"wake")
Pending == IF journal.format = 1 THEN IF journal.phase = "reserved" THEN {S(journal.gen)} ELSE {}
           ELSE journal.owed
Init ==
    /\ journal = IF Rolling THEN Legacy ELSE Record(0,"free",0,{})
    /\ clients = [w \in Actors |-> Idle]
    /\ service = [writes |-> [k \in Keys |-> 0], receipts |-> {}, acked |-> {},
                  volatile |-> {}, released |-> {}, lost |-> FALSE, duplicate |-> FALSE,
                  loser |-> FALSE, stale |-> FALSE, oldStale |-> FALSE, legacyTried |-> FALSE, dropped |-> FALSE]
Reserve ==
    LET g == journal.gen+1 IN
    /\ journal.format = 2 /\ journal.phase = "free" /\ g <= 2
    /\ journal' = Record(g,"reserved",journal.rev+1,
                         IF Durable THEN Pending \cup {S(g)} ELSE Pending)
    /\ service' = [service EXCEPT !.volatile = IF Durable THEN @ ELSE @ \cup {S(g)}]
    /\ UNCHANGED clients
Release ==
    LET g == journal.gen IN
    /\ journal.format = 2 /\ journal.phase = "reserved" /\ S(g) \in service.acked
    /\ journal' = Record(g,"free",journal.rev+1,IF Durable THEN Pending \cup {W(g)} ELSE Pending)
    /\ service' = [service EXCEPT !.released = @ \cup {g},
                   !.volatile = IF Durable THEN @ ELSE @ \cup {W(g)}]
    /\ UNCHANGED clients
Migrate ==
    /\ journal.format = 1
    /\ journal' = Record(journal.gen,journal.phase,journal.rev+1,
                         IF Fault = "omit-legacy" THEN {} ELSE Pending)
    /\ UNCHANGED <<clients,service>>
\* A legacy reader can actually acquire the old shape. On the new shape a
\* storage fence denies its write even if it supplies the current revision.
LegacyRead(w) ==
    /\ Old(w) /\ journal.format = 2 /\ clients[w] = Idle /\ ~service.legacyTried
    /\ clients' = [clients EXCEPT ![w] = [pc |-> "rewrite", rev |-> journal.rev,
                                           key |-> <<journal.gen,journal.phase>>]]
    /\ UNCHANGED <<journal,service>>
LegacyCAS(w) ==
    LET a == clients[w]
        allowed == a.rev = journal.rev /\ (journal.format = 1 \/ Fault = "legacy-write")
        oldShape == [format |-> 1, rev |-> a.rev+1, gen |-> a.key[1], phase |-> a.key[2]]
    IN /\ a.pc = "rewrite"
       /\ journal' = IF allowed THEN oldShape ELSE journal
       /\ clients' = [clients EXCEPT ![w] = Idle]
       /\ service' = [service EXCEPT !.legacyTried = TRUE, !.dropped = @ \/ allowed,
                          !.loser = @ \/ ~allowed]
Pick(w) ==
    /\ clients[w] = Idle /\ (~Old(w) \/ journal.format = 1)
    /\ \E k \in Pending \cup service.volatile :
        clients' = [clients EXCEPT ![w] = [pc |-> "send", key |-> k, rev |-> journal.rev]]
    /\ UNCHANGED <<journal,service>>
Send(w) ==
    /\ clients[w].pc = "send"
    /\ clients' = [clients EXCEPT ![w].pc = "wire"]
    /\ UNCHANGED <<journal,service>>
Accept(w) ==
    LET k == clients[w].key IN
    /\ clients[w].pc = "wire"
    /\ clients' = [clients EXCEPT ![w].pc = "await"]
    /\ service' = [service EXCEPT !.duplicate = @ \/ service.writes[k] > 0,
        !.writes[k] = IF @ = 0 THEN 1 ELSE IF Fault = "duplicate" THEN 2 ELSE @]
    /\ UNCHANGED journal
Lose(w) ==
    /\ clients[w].pc = "await" /\ ~service.lost
    /\ clients' = [clients EXCEPT ![w] = Idle]
    /\ service' = [service EXCEPT !.lost = TRUE]
    /\ UNCHANGED journal
Publish ==
    \E k \in Keys \ service.receipts :
        /\ service.writes[k] > 0
        /\ service' = [service EXCEPT !.receipts = @ \cup {k}]
        /\ UNCHANGED <<journal,clients>>
Observe(w) ==
    /\ clients[w].pc \in {"await","send"} /\ clients[w].key \in service.receipts
    /\ clients' = [clients EXCEPT ![w].pc = "ack"]
    /\ UNCHANGED <<journal,service>>
Ack(w) ==
    LET a == clients[w]
        debts == Pending \cup service.volatile
        aliases == {k \in debts : k[3] = a.key[3]}
        unsafe == Fault = "stale-ack" \/ (Fault = "legacy-ack" /\ Old(w))
        target == IF unsafe /\ aliases # {} THEN CHOOSE k \in aliases : TRUE
                  ELSE a.key
        win == journal.format = 2 /\ target \in debts /\
               (unsafe \/ (~Old(w) /\ journal.rev = a.rev /\ target = a.key))
    IN /\ a.pc = "ack"
       /\ clients' = [clients EXCEPT ![w] = Idle]
       /\ journal' = IF win THEN [journal EXCEPT !.rev = @+1, !.owed = @ \ {target}] ELSE journal
       /\ service' = [service EXCEPT !.acked = IF win THEN @ \cup {target} ELSE @,
                        !.volatile = IF win THEN @ \ {target} ELSE @,
                        !.loser = @ \/ ~win,
                        !.oldStale = @ \/ (Old(w) /\ ~win /\ \E k \in aliases : k # a.key),
                        !.stale = @ \/ (~win /\ \E k \in aliases : k # a.key)]
CrashSender ==
    /\ ~Durable /\ ~service.dropped /\ service.volatile # {}
    /\ service' = [service EXCEPT !.dropped = TRUE, !.volatile = {}]
    /\ UNCHANGED <<journal,clients>>
Work(w) == LegacyRead(w) \/ LegacyCAS(w) \/ Pick(w) \/ Send(w) \/ Accept(w) \/ Lose(w) \/ Observe(w) \/ Ack(w)
Next == Reserve \/ Release \/ Migrate \/ CrashSender \/ Publish \/ \E w \in Actors : Work(w)
Fair == WF_state(Reserve) /\ WF_state(Release) /\ WF_state(Migrate)
        /\ WF_state(Publish) /\ (\A w \in Actors : WF_state(Work(w)))
AckSafe == service.acked \subseteq service.receipts
Single == \A k \in Keys : service.writes[k] <= 1
Progress == \A g \in 1..2 : (journal.gen >= g) ~>
             (S(g) \in service.receipts /\ g \in service.released /\ W(g) \in service.receipts)
Released == \A g \in 1..2 : (journal.gen >= g) ~> (g \in service.released)
NoOverlap == ~(service.oldStale /\ service.legacyTried /\ service.acked = Keys)
NoRace == ~(service.stale /\ service.duplicate /\ service.lost /\ service.loser /\
            {1,2} = service.released /\ service.acked = Keys)
=============================================================================
