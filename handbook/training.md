# Practice flights

Use a disposable mission and record the slot, track ID and channel for each exercise. Pause between exercises to verify TX OFF.

## 1 • Inspect without retargeting

Follow [first flight](flight.md) to assign radar A. Keep TX off. Inspect radar B on HSD, then reopen JAM or OPERATE. **Pass** when the inspected ID is B and the assigned channel still shows A. If both names are identical, compare IDs.

## 2 • Follow a change of state

Start TX in the training scenario. Watch a single row through a normal REACQ interval. If a grade drops below the method threshold, note the indicated track and recall it on MON with PB19. Continue collection and compare the ID after recovery. **Pass** when you can distinguish normal REACQ from insufficient quality. Record an unobserved alert as untested.

## 3 • Share a timing job

Use the [two-client setup](checks.md). Select a timing job on aircraft one. On aircraft two find Shared by. Compare the requester’s objective with its live quality, then release the job. **Pass** when both aircraft recover capacity and independent assignments survive.

[![Generated TDOA objective met with hold and release controls](images/32-esm-tdoa-complete.png)](images/32-esm-tdoa-complete.png)

## 4 • Practise cancellation

With a spare destination, open EMIT and arm a transfer. Cancel **before confirmation**. Verify the prompt clears and the right HSD remains. During a real transfer, cancellation cannot undo previously entered fields.
