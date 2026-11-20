------------------------------- MODULE Marker -------------------------------
EXTENDS QueueIdentity, FiniteSets
CONSTANTS Repository, Fault, EnabledNotices
VARIABLE book
Reasons == {"conflict","review-blocking","review-unstable","no-accepted-verdict","hold"}
Facts(r) == [conflict |-> r = "conflict", pending |-> r = "review-blocking",
             stable |-> r # "review-unstable", accepted |-> r # "no-accepted-verdict", hold |-> r = "hold"]
Classify(f) == CASE f.conflict -> IF Fault = "wrong-reason" THEN "hold" ELSE "conflict"
                 [] ~f.stable -> "review-unstable" [] f.pending -> "review-blocking"
                 [] ~f.accepted -> "no-accepted-verdict" [] f.hold -> "hold"
Evidence(p,h,f) == [pr |-> p, head |-> h, facts |-> f]
Key(n) == IF Fault = "key-without-head" THEN <<n.repo,n.pr,n.reason>> ELSE NoticeId(n)
Save(e) ==
    LET n == NoticeFor(Repository,e.pr,e.head,Classify(e.facts))
    IN IF ~EnabledNotices \/ Fault = "drop-notice" \/ (\E old \in book.ledger : Key(old) = Key(n))
       THEN book.ledger ELSE book.ledger \cup {n}
Init == book \in {[phase |-> "capture", first |-> Facts(r), evidence |-> {}, ledger |-> {},
                  comments |-> {}, firstId |-> [p \in 1..2 |-> 0], nextId |-> 1, workers |-> [w \in 1..2 |-> "read"],
                  target |-> [w \in 1..2 |-> 0], lost |-> FALSE, pr |-> 1] : r \in Reasons}
Body(p) == {n \in book.ledger : n.repo = Repository /\ n.pr = p}
Here(p) == Markers(book.comments,Repository,p)
ObserveFirst ==
    LET e == Evidence(1,1,book.first) IN
    /\ book.phase = "capture"
    /\ book' = [book EXCEPT !.evidence = {e}, !.ledger = Save(e), !.phase = "publish"]
Read(w) ==
    /\ book.phase = "publish" /\ book.workers[w] = "read"
    /\ book' = [book EXCEPT !.workers[w] = IF Body(1) = {} THEN "done"
                  ELSE IF Here(1) = {} \/ Fault = "append-notice" THEN "post" ELSE "patch",
                  !.target[w] = IF Here(1) = {} THEN 0 ELSE Oldest(Here(1)).id]
Post(w) ==
    /\ book.workers[w] = "post"
    /\ book' = [book EXCEPT !.comments = @ \cup {Comment(book.nextId,Repository,1,Body(1))},
                 !.firstId[1] = IF @ = 0 THEN book.nextId ELSE @, !.nextId = @+1, !.workers[w] = "receipt"]
Patch(w) ==
    /\ book.workers[w] = "patch"
    /\ \E c \in Here(1) : /\ c.id = book.target[w]
                         /\ book' = [book EXCEPT !.comments = PatchComment(@,c,Body(1)),
                                                !.workers[w] = "receipt"]
Receipt(w) ==
    /\ book.workers[w] = "receipt"
    /\ book' = [book EXCEPT !.workers[w] = "done"]
LostPostReply(w) ==
    /\ ~book.lost /\ book.workers[w] = "receipt" /\ book.target[w] = 0
    /\ book' = [book EXCEPT !.workers[w] = "post", !.lost = TRUE]
NextObservation ==
    LET e == CASE book.phase = "publish" -> Evidence(1,1,Facts("review-unstable"))
               [] book.phase = "stable-review" -> Evidence(1,1,Facts("review-blocking"))
               [] book.phase = "new-head" -> Evidence(1,2,book.first)
               [] OTHER -> Evidence(2,1,book.first)
    IN /\ book.phase \in {"publish","stable-review","new-head","other-pr"}
       /\ \A w \in 1..2 : book.workers[w] = "done"
       /\ book' = [book EXCEPT !.evidence = @ \cup {e}, !.ledger = Save(e),
                    !.phase = CASE @ = "publish" -> "stable-review" [] @ = "stable-review" -> "new-head"
                                [] @ = "new-head" -> "other-pr" [] OTHER -> "tick"]
\* A successful subsequent tick sees all completed creates. It patches
\* the oldest by ID, then deletes each other queue-owned ID separately.
Tick ==
    LET p == book.pr
        found == Here(p)
    IN /\ book.phase = "tick"
       /\ IF Body(p) # {} /\ found = {} THEN
             book' = [book EXCEPT !.comments = @ \cup {Comment(book.nextId,Repository,p,Body(p))},
                                  !.firstId[p] = IF @ = 0 THEN book.nextId ELSE @, !.nextId = @+1]
          ELSE IF found # {} /\ Oldest(found).body # Body(p) THEN
             book' = [book EXCEPT !.comments = PatchComment(@,Oldest(found),Body(p))]
          ELSE IF Cardinality(found) > 1 /\ Fault # "keep-duplicates" THEN
             \E c \in found \ {Oldest(found)} : book' = [book EXCEPT !.comments = @ \ {c}]
          ELSE book' = [book EXCEPT !.phase = IF p = 2 THEN "done" ELSE @, !.pr = IF p = 1 THEN 2 ELSE @]
Next == ObserveFirst \/ NextObservation \/ Tick \/
        \E w \in 1..2 : Read(w) \/ Post(w) \/ Patch(w) \/ Receipt(w) \/ LostPostReply(w)
\* The oracle maps raw provider facts back to their meaning independently
\* of the classifier, the persisted intent and the rendered comment.
Expected(p) == {NoticeFor(Repository,p,e.head,r) :
                <<e,r>> \in {x \in book.evidence \X Reasons : x[1].pr = p /\ x[1].facts = Facts(x[2])}}
Correct == \A p \in 1..2 : \A c \in Here(p) : c.body \subseteq Expected(p)
Explained == <>(book.phase = "done" /\ \A p \in 1..2 :
                    Cardinality(Here(p)) = 1 /\ Oldest(Here(p)).id = book.firstId[p] /\ Oldest(Here(p)).body = Expected(p))
NoDuplicates == ~(~book.lost /\ Cardinality(Here(1)) > 1)
NoTimeoutDuplicate == ~(book.lost /\ book.workers[2] = "read" /\ Cardinality(Here(1)) > 1)
=============================================================================
