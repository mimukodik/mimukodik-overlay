--------------------------- MODULE ReviewSnapshot ---------------------------
EXTENDS Naturals, Sequences

CONSTANT AppendOnlyReviews
VARIABLES reviews, requests, pc, left, right, atDetails, tries
vars == <<reviews, requests, pc, left, right, atDetails, tries>>

\* Two stable IDs, one row per page, one immutable pinned commit per row.
\* Chronological pagination is linearizable per page. The complete first and
\* second collections are deliberately not modeled as atomic operations.
Row(i) == [id |-> i, state |-> "APPROVED", commit_id |-> i,
           user |-> i, submitted_at |-> i]
EmptySample == [reviews |-> <<>>, requests |-> FALSE]
Init == /\ reviews = <<Row(1)>> /\ requests = FALSE /\ pc = "left"
        /\ left = <<>> /\ right = <<>> /\ atDetails = EmptySample /\ tries = 1
AppendReview ==
    /\ Len(reviews) < 2 /\ reviews' = Append(reviews,Row(2))
    /\ UNCHANGED <<requests,pc,left,right,atDetails,tries>>
EditReview ==
    \E i \in DOMAIN reviews :
        /\ reviews[i].state = "APPROVED" \/ ~AppendOnlyReviews
        /\ reviews' = [reviews EXCEPT ![i].state =
                         IF @ = "APPROVED" THEN "DISMISSED" ELSE "APPROVED"]
        /\ UNCHANGED <<requests,pc,left,right,atDetails,tries>>
EditRequests ==
    /\ requests' = ~requests /\ UNCHANGED <<reviews,pc,left,right,atDetails,tries>>
ReadPage ==
    LET seen == IF pc = "left" THEN left ELSE right
        n == Len(seen)+1
        page == Append(seen,reviews[n])
    IN /\ pc \in {"left","right"}
       /\ IF n <= Len(reviews)
          THEN /\ left' = IF pc = "left" THEN page ELSE left
               /\ right' = IF pc = "right" THEN page ELSE right
               /\ UNCHANGED pc
          ELSE /\ pc' = IF pc = "left" THEN "details" ELSE "compare"
               /\ UNCHANGED <<left,right>>
       /\ UNCHANGED <<reviews,requests,atDetails,tries>>
ReadDetails ==
    /\ pc = "details" /\ pc' = "right"
    /\ atDetails' = [reviews |-> reviews, requests |-> requests]
    /\ UNCHANGED <<reviews,requests,left,right,tries>>
Compare ==
    /\ pc = "compare"
    /\ IF left = right
       THEN /\ pc' = "accepted" /\ UNCHANGED <<left,right,tries>>
       ELSE IF tries = 2
            THEN /\ pc' = "refused" /\ UNCHANGED <<left,right,tries>>
            ELSE /\ pc' = "left" /\ tries' = tries+1 /\ left' = <<>> /\ right' = <<>>
    /\ UNCHANGED <<reviews,requests,atDetails>>
Next == ReadPage \/ ReadDetails \/ Compare \/ AppendReview \/ EditReview \/ EditRequests
\* The details read supplies requests directly. Its hidden reviews field is
\* an independent oracle for the reviews at that same instant.
CoherentAtDetails == pc = "accepted" => right = atDetails.reviews
=============================================================================
