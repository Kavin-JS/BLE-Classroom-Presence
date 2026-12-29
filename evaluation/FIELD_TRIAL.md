# Classroom trial

The paper's error rates come from a radio model. One real class turns them into measurements.

1. Get written consent from everyone taking part, and ask the department whether ethics approval is needed.
2. Add each phone to `REGISTERED_DEVICES` in `server.py` **and** to `isRegisteredDevice()` / `isRegisteredName()` in the
   firmware. Use codes such as `ATTEND-01`, not names. Flash `node_1.ino` and `node_2.ino`.
3. Put the nodes at opposite ends of the room. Write down the room size and node positions, and take a photo.
4. Start the server. It appends every detection and heartbeat to `data/trace.csv`.
5. One person keeps the manual log, `truth.csv`:

   ```
   device_name,entered,left
   ATTEND-01,2027-01-12T09:00:00,2027-01-12T10:00:00
   ATTEND-02,2027-01-12T09:00:00,2027-01-12T09:30:00
   ATTEND-03,,
   ```
   Ask a few people to follow a script: leave at half time, take a 3 minute break, leave for 8 minutes, and stand
   outside the door next to Node 1 for the whole class.
6. Afterwards run

   ```
   python3 evaluation/analyse_trial.py data/trace.csv truth.csv 2027-01-12T09:00:00 2027-01-12T10:00:00
   ```

Ten or more phones over three classes would support a results table. Report counts, not only percentages.

`python3 evaluation/simulate.py` reruns the simulation (about 5 minutes on 4 cores), and
`python3 evaluation/make_figures.py` redraws the figures.
