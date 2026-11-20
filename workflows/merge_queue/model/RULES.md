# Rules a PR author can check

1. **P1** A PR lands only if a green CI run exists on a tree that contains it.
2. **P2** A task uses a saved answer only for the same operation on the same subject, including the same head revision when it asks about CI.
3. **P3** Every committed lane change eventually gets the action it calls for, whether that means starting a land task, starting the next queue check, or releasing the lane.
4. **P4** Every reserved train eventually gives up the lane.
5. **P5** If my PR is still eligible after another member of my train lands, the queue must never defer it as refused because it replayed an earlier build.

P5 names the additional harm in H-1. A PR author can see a refusal even if the tree was green, the lane was freed and every dispatch happened.
