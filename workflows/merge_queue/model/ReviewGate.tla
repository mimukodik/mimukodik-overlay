---------------------------- MODULE ReviewGate ----------------------------
EXTENDS Naturals, Sequences
CONSTANTS Sandwich, Fault, MemberCount, AppendOnly, FreshReads

Row(i,user,status,head) == [id |-> i, state |-> status, commit_id |-> head, user |-> user, submitted_at |-> i]
Statuses == {"APPROVED","CHANGES_REQUESTED"}
Objection(rows,head) == \E i \in DOMAIN rows :
    /\ rows[i].commit_id = head /\ rows[i].state = "CHANGES_REQUESTED"
    /\ \A j \in (i+1)..Len(rows) : rows[j].user # rows[i].user \/ rows[j].commit_id # head
Blocked(s) == s.request \/ Objection(s.rows,s.observed)
FirstStep == IF Sandwich THEN "left" ELSE "details"
Starts == {[pc |-> FirstStep, member |-> 1, observed |-> p, rows |-> <<Row(1,1,status,p)>>,
            request |-> FALSE, editedRequest |-> FALSE, left |-> <<>>, right |-> <<>>,
            reqSample |-> FALSE, sampleClear |-> FALSE, ordered |-> FALSE, detailRows |-> <<>>, coherent |-> TRUE, evidence |-> {},
            sampled |-> FALSE, changedSince |-> FALSE,
            everClear |-> status = "APPROVED", interval |-> "none", tries |-> 1] :
            p \in 1..MemberCount, status \in Statuses}
Rows(s) == IF s.member = s.observed THEN s.rows ELSE <<>>
ReadPage(s,side) ==
    LET page == IF side = "left" THEN s.left ELSE s.right
        i == Len(page)+1
    IN IF i > Len(Rows(s))
       THEN [s EXCEPT !.pc = IF side = "left" THEN "details" ELSE "compare"]
       ELSE IF side = "left" THEN [s EXCEPT !.left = Append(@,Rows(s)[i])]
            ELSE [s EXCEPT !.right = Append(@,Rows(s)[i])]
ReadDetails(s,intent) ==
    [s EXCEPT !.reqSample = s.member = s.observed /\ s.request,
       !.sampleClear = IF s.member = s.observed THEN ~Blocked(s) ELSE @,
       !.sampled = TRUE, !.changedSince = FALSE, !.detailRows = Rows(s),
       !.ordered = IF s.member = s.observed THEN intent ELSE @,
       !.pc = IF Sandwich /\ Fault = "omit-second" THEN "compare" ELSE "right"]
Agree(s) == IF Fault = "ids-only"
            THEN [i \in DOMAIN s.left |-> s.left[i].id] = [i \in DOMAIN s.right |-> s.right[i].id]
            ELSE s.left = s.right
Compare(s) ==
    LET matches == ~Sandwich \/ Fault = "omit-second" \/ Agree(s)
        rows == IF Sandwich THEN s.left ELSE s.right
        receipt == [pr |-> s.member, requested |-> s.reqSample, rows |-> rows, equal |-> s.left = s.right]
        finished == s.member = MemberCount
    IN IF ~matches THEN
            IF s.tries = 2 THEN [s EXCEPT !.pc = "refused"]
            ELSE [s EXCEPT !.tries = @+1, !.pc = FirstStep, !.left = <<>>, !.right = <<>>]
       ELSE IF s.reqSample \/ Objection(IF Fault = "ignore-review-head"
                                     THEN [i \in DOMAIN rows |-> [rows[i] EXCEPT !.commit_id = s.member]]
                                     ELSE rows,s.member) THEN [s EXCEPT !.pc = "refused"]
       ELSE IF finished THEN [s EXCEPT !.pc = "approved", !.evidence = @ \cup {receipt}, !.coherent = @ /\ rows = s.detailRows]
       ELSE [s EXCEPT !.evidence = @ \cup {receipt}, !.coherent = @ /\ rows = s.detailRows, !.member = @+1, !.pc = FirstStep, !.tries = 1, !.left = <<>>, !.right = <<>>]
Read(s,intent) ==
    CASE s.pc = "right" /\ ~FreshReads /\ Fault \in {"none","stale-page"} ->
            {ReadPage(s,s.pc), [ReadPage([s EXCEPT !.rows = s.left],s.pc) EXCEPT !.rows = s.rows]}
      [] s.pc \in {"left","right"} -> {ReadPage(s,s.pc)}
      [] s.pc = "details" -> {ReadDetails(s,intent)} \cup
             (IF ~FreshReads /\ Fault \in {"none","stale-details"}
              THEN {[ReadDetails(s,intent) EXCEPT !.reqSample = FALSE]} ELSE {})
      [] s.pc = "compare" -> {Compare(s)}
      [] OTHER -> {}
Edits(s) ==
    (IF Len(s.rows) < 2 THEN {[s EXCEPT !.rows = Append(@,Row(2,user,status,head))] :
         user \in 1..2, status \in Statuses, head \in {0,s.observed}}
     ELSE {})
    \cup {[s EXCEPT !.rows[i].state = "DISMISSED"] :
              i \in {j \in DOMAIN s.rows : s.rows[j].state # "DISMISSED"}}
    \cup (IF AppendOnly THEN {} ELSE {[s EXCEPT !.rows[i].state = status] :
                 i \in DOMAIN s.rows, status \in Statuses})
    \cup (IF s.editedRequest THEN {} ELSE {[s EXCEPT !.request = TRUE, !.editedRequest = TRUE]})
Change(s,pending) ==
    {[t EXCEPT !.everClear = s.everClear \/ ~Blocked(t),
               !.changedSince = s.changedSince \/ s.sampled,
               !.interval = IF ~Blocked(s) /\ Blocked(t)
                            THEN CASE pending -> "in-flight"
                                   [] s.member > s.observed /\ s.pc \in {"left","details"} -> "later-member"
                                   [] s.member = s.observed /\ s.pc = "right" -> "second-read"
                                   [] OTHER -> "other"
                            ELSE @] : t \in Edits(s)}
=============================================================================
