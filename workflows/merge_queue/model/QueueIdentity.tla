-------------------------- MODULE QueueIdentity --------------------------
EXTENDS Naturals
DeliveryId(repo,g,kind) == <<repo,g,kind>>
NoticeFor(repo,pr,head,why) == [repo |-> repo, pr |-> pr, head |-> head, reason |-> why]
NoticeId(n) == <<n.repo,n.pr,n.head,n.reason>>
Markers(comments,repo,pr) == {c \in comments : c.repo = repo /\ c.pr = pr}
Oldest(markers) == CHOOSE c \in markers : \A x \in markers : c.id <= x.id
Comment(id,repo,pr,body) == [id |-> id, repo |-> repo, pr |-> pr, body |-> body]
PatchComment(comments,c,body) == (comments \ {c}) \cup {[c EXCEPT !.body = body]}
=============================================================================
