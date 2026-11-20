------------------------------- MODULE Lanes -------------------------------
EXTENDS QueueIdentity, FiniteSets
CONSTANT Fault
Repos == {"A","B"}
Jobs == {"start","wake"}
VARIABLES phase, receiver, refs, comments
vars == <<phase,receiver,refs,comments>>
Init == /\ phase = [r \in Repos |-> "start"] /\ receiver = {} /\ refs = {} /\ comments = {}
Branch == "merge-train/1/1"
Message(r) == NoticeFor(r,1,1,"conflict")
Id(r,kind) ==
    IF kind = "notice" THEN
       IF Fault = "unscoped-notice" THEN <<"notice",1,1,"conflict">> ELSE NoticeId(Message(r))
    ELSE IF Fault = "unscoped-delivery" THEN <<1,kind>> ELSE DeliveryId(r,1,kind)
Receive(r,kind,next) ==
    LET id == Id(r,kind)
        fresh == ~\E e \in receiver : e.id = id
    IN /\ phase[r] = kind
       /\ receiver' = IF fresh THEN receiver \cup {[id |-> id, repo |-> r, kind |-> kind]} ELSE receiver
       /\ comments' = IF fresh /\ kind = "notice"
                       THEN comments \cup {Comment(Cardinality(comments)+1,r,1,{Message(r)})} ELSE comments
       /\ phase' = [phase EXCEPT ![r] = next]
       /\ UNCHANGED refs
Push(r) == /\ phase[r] = "push" /\ refs' = refs \cup {<<r,Branch>>}
           /\ phase' = [phase EXCEPT ![r] = "notice"] /\ UNCHANGED <<receiver,comments>>
Next == \E r \in Repos : Receive(r,"start","push") \/ Push(r) \/ Receive(r,"notice","wake") \/ Receive(r,"wake","done")
Spec == Init /\ [][Next]_vars /\ WF_vars(Next)
BothServed == <>(\A r \in Repos : phase[r] = "done")
Isolated == \A r \in Repos : phase[r] = "done" =>
    /\ <<r,Branch>> \in refs
    /\ \A k \in Jobs : \E e \in receiver : e.repo = r /\ e.kind = k
    /\ \E c \in Markers(comments,r,1) : c.body = {Message(r)}
=============================================================================
