--------------------------- MODULE Eligibility ---------------------------
EXTENDS Naturals, Sequences, FiniteSets
CONSTANTS Modern, Fault
VARIABLE book

\* A green result is saved at one operation/subject, then that same PR
\* can acquire a red head before a replay asks for the result again.
CIKey(h) == IF Modern /\ Fault # "omit-head" THEN <<"runs",1,h>> ELSE <<"runs",1>>
MovingInit == book = [pc |-> "read", head |-> 1, replay |-> FALSE, memo |-> {}, decisions |-> {}]
ReadCI ==
    LET h == book.head
        hits == {e \in book.memo : e.key = CIKey(h)}
        r == IF hits = {} THEN [key |-> CIKey(h), head |-> h, green |-> h = 1]
             ELSE CHOOSE e \in hits : TRUE
    IN /\ book.pc = "read"
       /\ book' = [book EXCEPT !.pc = IF book.replay THEN "done" ELSE "interrupted",
                  !.memo = @ \cup {r}, !.decisions = IF book.replay
                    THEN {[requested |-> h, evidence |-> r.head, admitted |-> r.green]} ELSE @]
ReplayRead == /\ book.pc = "interrupted"
              /\ \E h \in {1,2} : book' = [book EXCEPT !.head = h, !.replay = TRUE, !.pc = "read"]
MovingNext == ReadCI \/ ReplayRead
BoundEvidence == \A d \in book.decisions : d.requested = d.evidence

\* An abandoned train has three pinned heads. A fourth eligible arrival
\* waits behind them. Each held head has its own current observation.
Reasons == {"conflict","review-blocking","no-accepted-verdict","hold"}
Pin(p) == [pr |-> p, head |-> 10+p]
FIFO == <<1,2,3,4>>
QueueInit ==
    book \in {[pc |-> "release", held |-> <<1,2,3>>, fifo |-> FIFO,
              reason |-> observations, disposition |-> {}, selected |-> <<>>] :
             observations \in [1..3 -> Reasons \cup {"clear"}]}
Held == {book.held[i] : i \in DOMAIN book.held}
ReleaseMembers ==
    LET refused == {p \in Held : book.reason[p] # "clear"}
        keep(p) == p \notin refused /\ ~(Fault = "skip-suffix" /\ p = 2)
        observed(p) == IF Fault = "borrow-refusal" THEN book.reason[1] ELSE book.reason[p]
        rows == {[pin |-> Pin(p), disposition |-> IF observed(p) = "clear" THEN "retry" ELSE "decline",
                  reason |-> observed(p)] : p \in Held}
    IN /\ book.pc = "release"
       /\ book' = [book EXCEPT !.pc = "scan", !.disposition = rows, !.fifo = SelectSeq(@,keep)]
SelectOne ==
    /\ book.pc = "scan"
    /\ book' = IF Len(book.fifo) = 0 THEN [book EXCEPT !.pc = "done"]
               ELSE [book EXCEPT !.selected = Append(@,Head(book.fifo)), !.fifo = Tail(@)]
QueueNext == ReleaseMembers \/ SelectOne
Justified == \A p \in Held :
    \E d \in book.disposition :
       /\ d.pin = Pin(p) /\ d.reason = book.reason[p]
       /\ (d.disposition = "retry") = (book.reason[p] = "clear")
Eligible(p) == IF p \in Held THEN book.reason[p] = "clear" ELSE TRUE
SuffixProgress == <>(book.pc = "done" /\ book.selected = SelectSeq(FIFO,Eligible) /\ Justified)
NoSkippedSuffix == ~(book.pc = "done" /\ Eligible(2) /\ 2 \notin {book.selected[i] : i \in DOMAIN book.selected})

\* Each fixture starts with a persisted deferral and ticks a free lane.
\* A changed digest or head makes it independently eligible before expiry.
ExpiryInit ==
    book \in {[pc |-> "scan", age |-> age, head |-> h, digest |-> d,
             saved |-> [head |-> 1, digest |-> "old"], selected |-> FALSE] :
             age \in {21599,21600,21601}, h \in {1,2}, d \in {"old","new"}}
ExpiryNext ==
    LET same == book.head = book.saved.head /\ book.digest = book.saved.digest
        fresh == IF Fault = "inclusive" THEN book.age <= 21600 ELSE book.age < 21600
    IN /\ book.pc = "scan"
       /\ book' = [book EXCEPT !.pc = "done", !.selected = ~(same /\ fresh)]
ExpiryCorrect == book.pc = "done" =>
    (book.selected = (book.head # 1 \/ book.digest # "old" \/ book.age \in {21600,21601}))
=============================================================================
