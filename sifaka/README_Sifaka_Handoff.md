# Handoff: Coquerel's sifaka (lemur) for Unreal Engine 5

This document is for an AI agent, or a person, who will put the animal into an Unreal Engine 5 project. It is self-contained; the two zips add longer guides.

## 1. Status

| Item | State |
|---|---|
| Model, 4 levels of detail, textures, skeleton | Finished |
| 14 animation clips | Finished |
| File checks | Passed. Every FBX was re-imported into a clean Blender scene and compared with its source |
| **Unreal import** | **Never tested.** Treat every Unreal step below as untested, and run the checks in section 9 |
| Materials, Physics Asset, Blueprints, Blend Space, sounds | **Not made. This is your job** |

## 2. Files

| File | Holds |
|---|---|
| `Sifaka_Unreal.zip` | Meshes, textures, rig source, `IMPORT_GUIDE.md` |
| `Sifaka_Animations.zip` | 14 clips, preview video, animation source, `ANIMATION_GUIDE.md` |

```
Sifaka_Unreal/
  Content/Meshes/      SK_Sifaka.fbx, SK_Sifaka_LOD1.fbx, SK_Sifaka_LOD2.fbx, SK_Sifaka_LOD3.fbx
  Content/Textures/    T_Sifaka_Body_BaseColor.jpg, T_Sifaka_Body_Normal.png, T_Sifaka_Body_ORM.png,
                       T_Sifaka_Fur_BaseColor.png, T_Sifaka_Eye_BaseColor.png
  Reference/           bones.csv (all bones, parents, positions), source_stats.json, verify_report.json
  Source_Blender/      Sifaka.blend (control rig, no clips)
Sifaka_Animations/
  Content/Animations/  AN_Sifaka_*.fbx (14 files)
  Previews/            Sifaka_Moves.mp4
  Reference/           anim_report.json (speeds, contact frames, measurements), verify_report.json
  Source_Blender/      Sifaka_Anims.blend (control rig with every clip as an action)
```

## 3. Technical facts

| Fact | Value |
|---|---|
| Units | 1 unit = 1 cm. Import at scale 1.0 |
| Height | 67 cm in the half-crouched bind pose |
| Origin | On the ground between the feet, at the `root` bone |
| Axes in the FBX | Z up, with the animal facing the file's declared front |
| Expected facing in Unreal | +Y, like the Unreal Mannequin, so the Mesh component needs **yaw −90** to face the character's forward (+X). Worked out from the file's axes, not tested |
| Skeleton | 115 bones, single root named `root`, at most 4 influences per vertex |
| Morph targets | None. Blinks and the jaw are bones |
| Animation | 30 fps, one FBX per clip, armature only, no mesh |

| Mesh | Triangles | Material slots | Suggested screen size |
|---|---|---|---|
| `SK_Sifaka` | 89,636 | Body, Fur, Eye | 1.0 |
| `SK_Sifaka_LOD1` | 44,000 | Body, Fur, Eye | 0.45 |
| `SK_Sifaka_LOD2` | 17,726 | Body, Fur, Eye | 0.2 |
| `SK_Sifaka_LOD3` | 4,584 | Body, Eye | 0.08 |

### Bones

Names match the Unreal Mannequin where the anatomy does. Sided bones end in `_l` or `_r`.

- **Trunk and head:** `root` > `pelvis` > `spine_01` to `spine_05` > `neck_01` > `neck_02` > `head` > `jaw`, `nose`
- **Face:** `eye_*`, `eyelid_upper_*`, `eyelid_lower_*`, `ear_*`, all under `head`
- **Arms:** `spine_05` > `clavicle_*` > `upperarm_*` > `lowerarm_*` > `hand_*`, with `lowerarm_twist_01_*` under `lowerarm_*`
- **Fingers:** `thumb`, `index`, `middle`, `ring`, `pinky`, each `_01_*` to `_03_*`, under `hand_*`
- **Legs:** `pelvis` > `thigh_*` > `calf_*` > `foot_*` > `ball_*`
- **Toes:** `toe2` to `toe5`, each `_01_*` to `_03_*`, under `ball_*`. The gripping big toe is `hallux_01_*` to `hallux_03_*`, under `foot_*`
- **Tail:** `pelvis` > `tail_01` to `tail_10`
- **IK goals:** `ik_foot_root` > `ik_foot_*`; `ik_hand_root` > `ik_hand_gun` > `ik_hand_*`. They follow the hands and feet in every clip

## 4. Import

**Meshes**

1. Import `SK_Sifaka.fbx` as a Skeletal Mesh with a new skeleton, scale 1.0, animations off.
2. Import its normals and **do not recompute them**. The fur cards borrow the body's normals, and recomputing makes the fur look harsh.
3. Add LOD1 to LOD3 to the same mesh with LOD Import, then set the screen sizes above.

**Textures**

| Texture | sRGB | Compression | Notes |
|---|---|---|---|
| `T_Sifaka_Body_BaseColor` | on | Default | 4K |
| `T_Sifaka_Body_Normal` | off | Normalmap | Already DirectX style. Leave Flip Green Channel off |
| `T_Sifaka_Body_ORM` | off | Masks | R = ambient occlusion, G = roughness, B = metallic (always 0) |
| `T_Sifaka_Fur_BaseColor` | on | BC7 | Alpha is the fur cut-out. Turn on Scale Mips for Alpha Coverage, Alpha 0.4 |
| `T_Sifaka_Eye_BaseColor` | on | Default | Also colours the tongue and teeth |

**Animations**

1. Import all 14 `AN_*.fbx` files with Import Only Animations, onto the skeleton that `SK_Sifaka` created.
2. Use the same scale and axis settings as the mesh.

## 5. Materials to make

| Material | Settings |
|---|---|
| `M_Sifaka_Body` | Default Lit. Base Color, Normal, ORM red to Ambient Occlusion, ORM green to Roughness. Specular 0.35 |
| `M_Sifaka_Fur` | Default Lit, **Masked**, **Two Sided**. RGB to Base Color. Alpha through DitherTemporalAA (Alpha Threshold 0.33) to Opacity Mask. Roughness 0.78, Specular 0.2 |
| `M_Sifaka_Eye` | Default Lit. Base Color, Roughness 0.06, Specular 0.38 |

If the fur looks speckled with small shadows, turn off Cast Shadow on the fur section only.

## 6. The clips

"Move at" is the speed the Character must travel for hands and feet to stay still on the ground. For another speed, set the Play Rate to actual speed ÷ this speed.

| Clip | Frames | Loop | Move at | Purpose |
|---|---|---|---|---|
| `AN_Sifaka_Idle` | 240 | yes | 0 | Standing idle |
| `AN_Sifaka_Quad_Idle` | 180 | yes | 0 | All-fours idle |
| `AN_Sifaka_Quad_Walk` | 28 | yes | 36 cm/s forward | All-fours walk |
| `AN_Sifaka_Quad_Run` | 14 | yes | 190 cm/s forward | All-fours bounding run |
| `AN_Sifaka_Stand_To_Quad` | 26 | no | 0 | Standing to all fours |
| `AN_Sifaka_Quad_To_Stand` | 26 | no | 0 | All fours to standing |
| `AN_Sifaka_Hop_Left` | 22 | yes | 120 cm/s to its left | Sideways hop |
| `AN_Sifaka_Hop_Right` | 22 | yes | 120 cm/s to its right | Sideways hop |
| `AN_Sifaka_Climb_Idle` | 180 | yes | 0 | Clinging to a trunk |
| `AN_Sifaka_Climb_Up` | 26 | yes | 30 cm/s up | Climbing |
| `AN_Sifaka_Jump_Start` | 20 | no | game jump | Crouch and push-off. Feet leave at frame 11 |
| `AN_Sifaka_Jump_Fall` | 24 | yes | game jump | In the air |
| `AN_Sifaka_Jump_Land` | 35 | no | 0 | Feet are on the ground from frame 0. Can blend out after 0.5 s |
| `AN_Sifaka_Leap` | 78 | no | **root motion, 132 cm** | One fixed long jump. Feet leave at frame 25, land at frame 43 |

- Only `AN_Sifaka_Leap` has root motion. Turn on Enable Root Motion for that clip alone.
- The clips share matching start and end poses, so 0.15 s blends are enough.

**Frames where hands and feet touch down** (for sound and dust notifies)

| Clip | Left foot | Right foot | Left hand | Right hand |
|---|---|---|---|---|
| `Quad_Walk` | 0 | 14 | 21 | 7 |
| `Quad_Run` | 0 | 2 | 7 | 9 |
| `Hop_Left` | 3 | 0 | | |
| `Hop_Right` | 0 | 3 | | |
| `Climb_Up` | 15 | 2 | 0 | 13 |
| `Stand_To_Quad` | | | 15 | 16 |

## 7. Gameplay setup

**Character**

- Suggested starting capsule: radius 11, half-height 34, with the Mesh at Z −34 and yaw −90. These are estimates to tune. A wider capsule would hit the trunk while climbing.
- Give the visual mesh room: on all fours the body and tail are longer than the capsule.

**Blend Space 1D for all fours**, axis `Speed` from 0 to 190: `Quad_Idle` at 0, `Quad_Walk` at 36, `Quad_Run` at 190. Walk and run start on the same foot. Speeds in between slide a little, so switch between 36 and 190 instead of holding a middle speed.

**State machine**

| State | Plays | Leaves when |
|---|---|---|
| Stand | `Idle` | Moves forward → Drop. Moves sideways → Hop. Jumps → JumpStart |
| Drop | `Stand_To_Quad` | Clip ends → AllFours |
| AllFours | Blend Space | Stopped for a moment → Rise |
| Rise | `Quad_To_Stand` | Clip ends → Stand |
| Hop | `Hop_Left` or `Hop_Right` | Sideways speed is 0 → Stand |
| JumpStart | `Jump_Start` | Clip ends → Fall |
| Fall | `Jump_Fall` | Is Falling is false → Land |
| Land | `Jump_Land` | 0.5 s or clip end → Stand |
| ClimbIdle / ClimbUp | `Climb_Idle` / `Climb_Up` | Climbing speed is 0 / above 0 |

- **Drop and Rise:** hold the speed at 0, or the feet slide.
- **Hop:** Max Walk Speed 120, Orient Rotation to Movement off. The bounce is inside the clip, so do not also launch the character.
- **Jump:** call Jump from a notify at frame 11 of `Jump_Start`, not when the key is pressed. The previews used a launch speed of 300 cm/s, about 46 cm high. For a quicker response, start the clip at 0.18 s.
- **Climb:** the clips fit a vertical trunk **7 cm thick** with its centre **14.6 cm in front of the root**. Snap the character there, facing the trunk. Use Flying movement at 30 cm/s up. To climb down, play `Climb_Up` at rate −1 and move down at 30 cm/s. Thicker trunks need Two Bone IK on the hands and feet.

**Optional**

- Tail: AnimDynamics or Rigid Body node from `tail_02` down.
- Blink: rotate `eyelid_upper_*` −50° and `eyelid_lower_*` +33° about their own X axis. Mouth: `jaw` −26° about its own X axis. These are Blender's axes, so check the sign in Unreal.

## 8. Rules

1. Do not rename, remove or re-parent bones. All clips and LODs share this skeleton.
2. Do not recompute normals or change the import scale.
3. Do not mix in `AN_Sifaka_*` files from an earlier download. Older clips use a different standing pose and a 150 cm/s run.
4. To edit a clip, open `Sifaka_Anims.blend`, work on the pink `CTRL_` bones, bake the result onto the skeleton, and export without the `CTRL_` bones, with Add Leaf Bones off and Only Deform Bones off.

## 9. Checks after import

- [ ] The mesh is about 67 cm tall, with `root` at the top of a 115-bone skeleton.
- [ ] Three material slots, in any order: Body, Fur, Eye.
- [ ] The fur has soft, see-through edges, not solid rectangles.
- [ ] With yaw −90, the face points along the Character's blue arrow. If not, turn the Mesh component, not the asset.
- [ ] `Quad_Walk` plays on the spot with the belly toward the ground, and planted feet stay still at 36 cm/s.
- [ ] `Hop_Left` moves toward the animal's own left.
- [ ] `Leap` moves 132 cm forward with root motion on.
- [ ] Hands and feet meet the bark on a 7 cm trunk.

## 10. Known limits

- In the run and in `Stand_To_Quad`, a forearm passes through the body fur by up to about 1 cm for a moment.
- There are no turn-in-place, hit, death, eating, climb-down or trunk-to-ground clips.
- No Physics Asset is supplied. Unreal can generate one; use capsules for the limbs, trunk and tail.
