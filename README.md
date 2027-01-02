# Euler Accelerator

> **A drop-in quality accelerator for ComfyUI** — better quality at the same steps, or comparable quality in fewer.

**`euler` or `er_sde`? ODE or SDE? Stop choosing.**
*Probably the last "lazy" sampler node you'll ever need.*

Every model page lists samplers with their own pros and cons — making it hard to pick just one.

**Euler Accelerator solves the dilemma in one node.**
You get clean, predictable composition and creativity along with crisp lines and rich detail — all in one drop-in sampler, at the exact same step count as `standard euler`.

A custom ComfyUI sampler node (**EulerAccelerator**) that uses a heterogeneous sampling architecture to achieve equal or higher quality at the same step count. 
It achieves higher quality at the same NFE, allowing you to match the quality of higher-step `euler` with fewer steps.
This allows you to lower the step count while maintaining quality, effectively turning it into a speed-up node.

Its core design intent is **quality enhancement** rather than simply reducing steps: swapping directly from your current sampler (for example, `euler` at 30 steps) gives you better quality at the exact same step count and compute cost—like a drop-in, side-effect-free quality booster.

It turns the trade-off between stability/speed and detail quality into an adjustable spectrum rather than a binary choice. 
While supporting both FLOW and EPS, its defaults and tuning are especially well-suited to Flow Matching models (such as Anima and MOSS).

`sampler_1` is fixed to `euler`, while `sampler_2` is selectable by the user.

Supports both **FLOW** and **EPS** models.
Both **ANIMA** and **MOSS** use **FLOW**.

- **Test Result (`ANIMA`):** `ER_SDE` `3M` with `switch_ratio: 0.30` at **20 steps** achieved quality comparable to `euler` at **30 steps**.

<img width="2562" height="1535" alt="image" src="https://github.com/user-attachments/assets/677d90fb-dcce-486d-bb1c-e9e7561184ef" />
<img width="2567" height="1396" alt="image" src="https://github.com/user-attachments/assets/c00c503c-f383-4eeb-bc81-b2150b17d8c6" />

## Installation

```bash
cd ComfyUI/custom_nodes
git clone https://github.com/AlteregoWT/euler_accelerator.git
```

No extra dependencies required.

<img width="1384" height="754" alt="7a5f806e17fd440c703e61338007c847" src="https://github.com/user-attachments/assets/f73de1b6-6e8e-429e-aba1-c44d059d0cdd" />

## Parameters

| Parameter | Options / Range | Default | Description |
| --- | --- | --- | --- |
| `model_type` | `FLOW`, `EPS` | `FLOW` | Model type. |
| `sampler_2` | `ER_SDE`, `DPMPP_SDE`, `ER_SDE (Sigma-space)` | `ER_SDE` | Second-stage sampler. |
| `order_2` | `1M`, `2M`, `3M` | `3M` | Order of the second-stage sampler. |
| `switch_ratio` | `0.0` – `1.0` | `0.30` | Step ratio before switching to the second stage. |

## Usage

Connect the output (`SAMPLER`) to `SamplerCustom` or `SamplerCustomAdvanced`.

- **Scheduler:** Using the `simple` scheduler is recommended
- **Speed & stability:** Use `ER_SDE` `3M` with `switch_ratio` around `0.30`
- **Speed & creativity:** Use `DPMPP_SDE` `2M` with `switch_ratio` around `0.20`–`0.30`
- **Higher contrast & detail:** Use `DPMPP_SDE` with `3M` (low step counts may cause VAE decoding artifacts or failures)
- **Lower step counts:** Setting `switch_ratio` around `0.50` can significantly reduce the required step count, though avoid setting it too high
- **Composition consistency (`ER_SDE (Sigma-space)`):** Runs ER-SDE directly in `s` space; under `FLOW`, it stays closer to `euler` composition and props with gentler detail refinement (equivalent to `ER_SDE` under `EPS`)

## License

MIT License
