# Coquerel's sifaka: import into Unreal Engine 5

A realistic, fully rigged Coquerel's sifaka built to match a reference photo: white plush coat, near-black chestnut arms, bib and thigh strips with orange fringes, slate-grey mask, pale blaze, comma-shaped nostrils, bare black ears and amber eyes. The fur is made of layered cards, so the outline is genuinely furry.

> The FBX files were checked by re-importing them into a clean Blender scene (`Reference/verify_report.json`). They were not run inside an Unreal project, so each step ends with something to check. Option names vary a little between engine versions.

## What is in the zip

| Folder | Contents |
|---|---|
| `Content/Meshes` | `SK_Sifaka.fbx` and three lighter levels of detail |
| `Content/Textures` | Skin colour (4K), normal and ORM (2K), fur cards (2K with alpha), eye (1K) |
| `Content/Animations` | `AN_Sifaka_Idle.fbx` and `AN_Sifaka_Leap.fbx` |
| `Reference` | Bone list, statistics, check reports |
| `Previews` | Renders and a video of both clips |
| `Source_Blender` | `Sifaka.blend` with the posing controls and both clips as actions |

| Level | Triangles | Suggested screen size |
|---|---|---|
| `SK_Sifaka` | 89,636 (47,052 skin, 40,664 fur, the rest eyes and mouth) | 1.0 |
| `SK_Sifaka_LOD1` | 44,000 | 0.45 |
| `SK_Sifaka_LOD2` | 17,726 | 0.2 |
| `SK_Sifaka_LOD3` | 4,584 (no fur cards) | 0.08 |

115 bones, at most 4 influences per vertex, 3 materials. The animal stands 67 cm tall in its half-crouched bind pose.

## Step 1: Meshes

1. Import `SK_Sifaka.fbx` as a **Skeletal Mesh**: Skeleton empty (creates a new one), import normals (do **not** recompute them: the fur cards borrow the body's normals so they shade softly), scale 1.0, Import Animations off.
2. Open it. In **Asset Details → LOD Settings**, set Number of LODs to 1, then use **LOD Import** to add LOD1, LOD2 and LOD3 from their files. Set the screen sizes from the table.
3. **Check:** about 67 cm tall, `root` at the top of the skeleton, `pelvis` below it.

## Step 2: Textures

Import everything in `Content/Textures`.

| Texture | Setting |
|---|---|
| `T_Sifaka_Body_BaseColor`, `T_Sifaka_Eye_BaseColor` | sRGB on |
| `T_Sifaka_Fur_BaseColor` | sRGB on; Compression **BC7** (or Default with alpha); tick **Scale Mips for Alpha Coverage** and set its Alpha to 0.4, so distant fur doesn't thin out |
| `T_Sifaka_Body_Normal` | Compression **Normalmap**. It is already DirectX style, so leave Flip Green Channel off |
| `T_Sifaka_Body_ORM` | sRGB **off**, Compression **Masks**. Red = ambient occlusion, green = roughness, blue = metallic (always 0) |

## Step 3: Materials

**`M_Sifaka_Body`**: Default Lit. Base colour, normal, and ORM red → Ambient Occlusion, green → Roughness. Specular 0.35.

**`M_Sifaka_Fur`**: Blend Mode **Masked**, **Two Sided** on, Default Lit.
- Base Color = the texture's RGB
- Opacity Mask = the texture's alpha → **DitherTemporalAA** (Alpha Threshold 0.33)
- Roughness 0.78, Specular 0.2
- For softer fur in close-ups, use the **Hair** shading model instead, with Scatter around 0.6.

**`M_Sifaka_Eye`**: Default Lit, Base Color, Roughness 0.06, Specular 0.38. It also colours the tongue and teeth.

If the fur looks speckled with small shadows, untick **Cast Shadow** on the fur section of the mesh (Asset Details → LOD0 → Sections). The skin beneath still casts the full shadow.

## Step 4: The rig

The body uses the Unreal Mannequin's bone names where the anatomy matches, so the IK Retargeter can map human clips onto it as a starting point.

| Part | Bones |
|---|---|
| Trunk and head | `pelvis`, `spine_01`–`05`, `neck_01`–`02`, `head`, `jaw`, `nose` |
| Face, each side | `eye`, `eyelid_upper`, `eyelid_lower`, `ear` |
| Arms | `clavicle`, `upperarm`, `lowerarm`, `lowerarm_twist_01`, `hand`, three bones per finger |
| Legs | `thigh`, `calf`, `foot`, `ball`, three bones per toe, and `hallux` (the gripping big toe) |
| Tail | `tail_01`–`tail_10` |
| Goals | `ik_foot_*`, `ik_hand_*` |

- **Blink:** rotate `eyelid_upper` −50° and `eyelid_lower` +33° about their own X axis.
- **Bite:** rotate `jaw` −26° about its own X axis.
- **Tail:** an **AnimDynamics** or **Rigid Body** node from `tail_02` down gives free secondary motion.

These angles are in Blender's axes. In Unreal, check the direction in the skeleton editor and flip the sign if a lid opens instead of closing.

## Step 5: The animations

Import both files from `Content/Animations` after the mesh.

1. In the import dialog, turn on **Import Only Animations** (older dialog: **Import Mesh** off, **Import Animations** on) and pick the skeleton that `SK_Sifaka` created. Use the same scale and axis settings as the mesh, and keep the full source or exported time.
2. You get two Animation Sequences at 30 fps:

| Sequence | Length | Loops | What happens |
|---|---|---|---|
| `AN_Sifaka_Idle` | 8.0 s (frames 0–240) | yes | Breathing, weight shifts from foot to foot, a look to its left, a sniff, a look up to its right, blinks, ear flicks, a hand drifting up to the chest, tail sway |
| `AN_Sifaka_Leap` | 2.6 s (frames 0–78) | no | Crouch with arms swept back, push-off, arms overhead in the air, feet-first landing and settle |

3. **Idle:** tick **Loop** where you play it. The first and last frames are identical, so there is no pop.
4. **Leap:** open the sequence and turn on **Enable Root Motion** (Asset Details → Root Motion). It carries the character **132 cm** forward. In the Animation Blueprint, set **Root Motion Mode** to *Root Motion from Everything*, or play the clip as a montage.
5. **Check:** the feet stay fixed to the ground in both clips, and the leap ends 132 cm ahead of where it began.

Useful frames in the leap, for sounds, effects or gameplay:

| Frame | Time | Event |
|---|---|---|
| 19 | 0.63 s | Deepest crouch |
| 25 | 0.83 s | Feet leave the ground |
| 34 | 1.13 s | Highest point |
| 43 | 1.43 s | Feet touch down |
| 47 | 1.57 s | Lowest point of the landing |

- Both clips begin and end in nearly the same stance, so a 0.15 s blend between them is enough.
- The jump rises inside the `pelvis`; `root` stays on the ground. The capsule therefore slides forward and does not lift. To clear a gap or a ledge, switch the character to **Flying** movement from frame 25 to 43.
- For a longer or shorter jump, use **Motion Warping** on the root between frames 20 and 43.
- If you add physics to the tail (Step 4), it replaces the tail motion in the clips.

## Animating in Blender

Open `Source_Blender/Sifaka.blend`, select the armature and enter Pose Mode. The pink `CTRL_` bones do the work:

| Control | Does |
|---|---|
| `CTRL_hand_*`, `CTRL_foot_*` | Place hands and feet (IK) |
| `CTRL_elbow_*`, `CTRL_knee_*` | Aim elbows and knees |
| `CTRL_fingers_*`, `CTRL_toes_*` | Rotate about X to close a fist or grip |
| `CTRL_tail` | Rotate about X to curl the whole tail |
| `CTRL_look` | Where the eyes look |
| `blink_l`, `blink_r`, `jaw_open` | Sliders in the armature's Object Properties → Custom Properties |

Both clips are in the file as actions on these controls: pick `AN_Sifaka_Idle` or `AN_Sifaka_Leap` in the Action Editor to play or edit them. Every moving channel has a key on every frame. To pose from scratch, unlink the action and clear the pose.

To export a clip of your own, first bake it onto the skeleton (**Pose → Animation → Bake Action**, with Visual Keying on), then export the armature alone with **Add Leaf Bones** off and **Only Deform Bones** off. Delete the `CTRL_` bones from the exported copy, or Unreal will add them to the skeleton.
