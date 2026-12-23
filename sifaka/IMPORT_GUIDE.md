# Coquerel's sifaka: import into Unreal Engine 5

A realistic, fully rigged Coquerel's sifaka built to match a reference photo: white plush coat, near-black chestnut arms, bib and thigh strips with orange fringes, slate-grey mask, pale blaze, comma-shaped nostrils, bare black ears and amber eyes. The fur is made of layered cards, so the outline is genuinely furry.

> The FBX files were checked by re-importing them into a clean Blender scene (`Reference/verify_report.json`). They were not run inside an Unreal project, so each step ends with something to check. Option names vary a little between engine versions.

## What is in the zip

| Folder | Contents |
|---|---|
| `Content/Meshes` | `SK_Sifaka.fbx` and three lighter levels of detail |
| `Content/Textures` | Skin colour (4K), normal and ORM (2K), fur cards (2K with alpha), eye (1K) |
| `Reference` | Bone list, statistics, check report |
| `Previews` | Renders |
| `Source_Blender` | `Sifaka.blend` with the posing controls |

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

## Step 5: Animations

Fourteen clips come in a separate download, `Sifaka_Animations.zip`: standing and all-fours idles, walk, run, sideways hops, climbing and jumping. Its `ANIMATION_GUIDE.html` covers importing them and setting up the Animation Blueprint.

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

The finished clips are in `Sifaka_Anims.blend`, in the animation download.

To export a clip of your own, first bake it onto the skeleton (**Pose → Animation → Bake Action**, with Visual Keying on), then export the armature alone with **Add Leaf Bones** off and **Only Deform Bones** off. Delete the `CTRL_` bones from the exported copy, or Unreal will add them to the skeleton.
