# Sifaka animations: use them in Unreal Engine 5

Fourteen clips at 30 fps on the `SK_Sifaka` skeleton (115 bones), for standing, all fours, hopping, climbing and jumping.

> The clips were checked by re-importing them into a clean Blender scene (`Reference/verify_report.json`): planted hands and feet drift less than 0.01 cm at the speeds below, and every loop closes exactly. They were not run inside an Unreal project. Option names vary a little between engine versions.

## Step 1: Import

1. Import the character first if you have not yet (`SK_Sifaka.fbx`, from `Sifaka_Unreal.zip`).
2. Select every file in `Content/Animations` and import them together. Turn on **Import Only Animations** (older dialog: **Import Mesh** off, **Import Animations** on) and pick the skeleton that `SK_Sifaka` created. Use the same scale and axis settings as the mesh.
3. If you imported an earlier version of these clips, let these replace all of them, and change the run speed from 150 to 190 in your Blend Space and movement settings.
4. **Check:** open `AN_Sifaka_Quad_Walk`. The animal walks on the spot, with its belly toward the ground.

## The clips

| Clip | Length | Loops | Move the character at | What happens |
|---|---|---|---|---|
| `AN_Sifaka_Idle` | 8.0 s | yes | 0 | Standing upright: breathing, looking around, blinks, ear flicks |
| `AN_Sifaka_Quad_Idle` | 6.0 s | yes | 0 | On all fours: looks to its left, sniffs the ground, looks to its right |
| `AN_Sifaka_Quad_Walk` | 0.93 s | yes | 36 cm/s forward | Four-beat walk, diagonal footfalls as in real primates |
| `AN_Sifaka_Quad_Run` | 0.47 s | yes | 190 cm/s forward | Bounding gallop: the back bunches, then stretches out |
| `AN_Sifaka_Stand_To_Quad` | 0.87 s | no | 0 | Drops onto its hands |
| `AN_Sifaka_Quad_To_Stand` | 0.87 s | no | 0 | Pushes back up |
| `AN_Sifaka_Hop_Left` | 0.73 s | yes | 120 cm/s to its left | The sifaka's sideways hop, arms out for balance |
| `AN_Sifaka_Hop_Right` | 0.73 s | yes | 120 cm/s to its right | The same, mirrored |
| `AN_Sifaka_Climb_Idle` | 6.0 s | yes | 0 | Clings to a trunk and peeks round both sides |
| `AN_Sifaka_Climb_Up` | 0.87 s | yes | 30 cm/s up | Hand over hand |
| `AN_Sifaka_Jump_Start` | 0.67 s | no | see Step 4 | Crouch and push-off; feet leave at 0.37 s (frame 11) |
| `AN_Sifaka_Jump_Fall` | 0.8 s | yes | see Step 4 | In the air, arms up, feet reaching for the ground |
| `AN_Sifaka_Jump_Land` | 1.17 s | no | 0 | Feet-first landing and recovery |
| `AN_Sifaka_Leap` | 2.6 s | no | root motion, 132 cm | One complete long jump |

The moving loops play on the spot: your Character Movement supplies the speed. Feet stay put on the ground when the speed matches the table. For any other speed, set the clip's **Play Rate** to *actual speed ÷ table speed*.

## Step 2: All fours

1. Create a **Blend Space 1D** on the sifaka skeleton. Name the axis `Speed`, range 0 to 190.
2. Add `AN_Sifaka_Quad_Idle` at 0, `AN_Sifaka_Quad_Walk` at 36 and `AN_Sifaka_Quad_Run` at 190. Walk and run both start as the left hind foot lands, so they stay in step.
3. Set the character's **Max Walk Speed** to 36 for walking and 190 for running, and switch between the two. Long stretches at speeds in between mix two different gaits and will slide a little.

## Step 3: State machine

In the Animation Blueprint, make these states. A 0.15 s blend suits every arrow.

| State | Plays | Leave when |
|---|---|---|
| Stand | `AN_Sifaka_Idle` | it starts to move forward → Drop; it moves sideways → Hop |
| Drop | `AN_Sifaka_Stand_To_Quad` | the clip has ended → All fours |
| All fours | the Blend Space | it has stood still for a moment → Rise |
| Rise | `AN_Sifaka_Quad_To_Stand` | the clip has ended → Stand |
| Hop | `AN_Sifaka_Hop_Left` or `_Right` | sideways speed is 0 → Stand |

- Hold the character's speed at 0 during Drop and Rise, or the feet will slide.
- For hopping, set Max Walk Speed to 120 and leave **Orient Rotation to Movement** off, so the body keeps facing forward while it travels sideways.
- The rise and fall of each hop is in the clip. Do not make the character jump as well.

## Step 4: Jumping

The body stays over the capsule in these three clips. The character's own jump supplies the height and distance.

1. Play `AN_Sifaka_Jump_Start` when the player presses jump. Add a notify at frame 11 and call **Jump** from it.
2. For a faster response, start the clip at 0.18 s, which skips most of the crouch.
3. When Jump_Start ends, loop `AN_Sifaka_Jump_Fall` until **Is Falling** is false.
4. Then play `AN_Sifaka_Jump_Land`. The feet are on the ground from its first frame. You can blend out to another state after 0.5 s.

For a fixed cinematic jump use `AN_Sifaka_Leap` with **Enable Root Motion** on. Feet leave at frame 25 and land at frame 43.

## Step 5: Climbing

- The clips are made for a vertical trunk **7 cm thick** with its centre **14.6 cm in front of the root**. When the climb starts, move the character to that distance and face it to the trunk.
- Set the movement mode to **Flying**, with an upward speed of 30 cm/s for `AN_Sifaka_Climb_Up` and 0 for `AN_Sifaka_Climb_Idle`.
- To climb down, play `AN_Sifaka_Climb_Up` at a play rate of −1 and move down at 30 cm/s.
- On a thicker or uneven trunk, use Two Bone IK toward the bark; the `ik_hand_*` and `ik_foot_*` bones follow the hands and feet in every clip.

## When hands and feet touch down (for sounds and dust)

| Clip | Left foot | Right foot | Left hand | Right hand |
|---|---|---|---|---|
| Quad_Walk | frame 0 | 14 | 21 | 7 |
| Quad_Run | 0 | 2 | 8 | 9 |
| Hop_Left | 3 | 0 | | |
| Hop_Right | 0 | 3 | | |
| Climb_Up | 15 | 2 | 0 | 13 |
| Stand_To_Quad | | | 15 | 16 |

## Editing in Blender

`Source_Blender/Sifaka_Anims.blend` has every clip as an action on the control rig. Pick one in the Action Editor to play or change it. The loops play on the spot there too.
