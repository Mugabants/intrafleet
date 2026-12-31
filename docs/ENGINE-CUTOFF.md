# Engine cut-off

Company admins, fleet managers and Intrafleet admins can stop a parked vehicle from starting, from its card on the live
map. The tracker does it by switching a relay wired to its digital output 1 (DOUT1). It was built for the Teltonika FMC920.

## Fit the relay

Have an auto electrician do this, with the tracker's manual at hand:

- **Cut the starter wire.** That only stops the next start. Cutting the fuel pump or ignition can stop a running engine,
  and the driver loses power steering and brake assistance.
- **Use the relay's normally closed contacts**, so the vehicle still starts if the tracker loses power or is removed.
- **DOUT1 switches to ground.** It goes on the negative side of the relay's coil. Check the coil's current against the
  limit in the tracker's manual, and put a diode across the coil.
- **Feed the coil from the ignition wire**, so a vehicle left cut off for days doesn't drain its battery.

Get the vehicle owner's written agreement first.

## Test it, parked

Do this on private ground, with someone at the vehicle and the engine off. Don't use it for real until every step works.

1. In the Admin area, open **Trackers**, press **Engine cut-off** on the vehicle's row and turn it on.
2. Wait until the vehicle has stood still for 2 minutes. On the live map, open it and press **Cut off engine**, tick the
   box and confirm.
3. The card should go from *Cutting off…* to *Cut off*. Try to start the vehicle: it shouldn't start.
4. Press **Turn engine back on**. When the card says *Can start*, the vehicle should start.
5. Cut it off again, then disconnect the tracker's power for a minute and reconnect it. See whether the vehicle is still
   cut off. If it starts, a restart clears the cut-off while the app still shows *Cut off*.
6. Turn it back on, and check that it starts before you leave.

If step 3 or 4 fails, turn **Engine cut-off** off again for that vehicle, once its engine is back on, until it's fixed.

## What the app checks

- The latest GPS reading must be valid, no more than 70 minutes old, and show the vehicle standing still for 2 minutes.
  The ignition reading isn't used, because it can be wrong.
- The command also tells the tracker not to switch above 10 km/h, in case the vehicle has just driven off.
- If the tracker isn't connected when someone presses **Cut off engine**, nothing is sent. Turning the engine back on is
  always allowed, and is kept until the tracker connects.
- The card says *Cut off* only after the tracker confirms. After 2 minutes without an answer it says so.
- **A command can get lost on the way, so the app sends it again until the tracker answers.** It repeats a cut-off about
  every 15 seconds for 10 minutes, and checks each time that the vehicle is still parked. If the vehicle has moved, the app
  stops trying. It repeats *turn back on* for up to 7 days, less often after the first 10 minutes.
- A newer command always replaces the one being repeated. The app can't see commands sent to the tracker by SMS, so press
  the button in the app too.
- Every command is recorded with who sent it, when, and the tracker's answer.
- While a vehicle is cut off, or may be, it can't be removed and its tracker can't be moved.
