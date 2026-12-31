# euler_accelerator

A custom ComfyUI sampler node (**EulerAccelerator**) that uses a heterogeneous sampling architecture to achieve equal or higher quality at the same step count. 
This allows you to lower the step count while maintaining quality, effectively turning it into a speed-up node.

Supports both **FLOW** and **EPS** models.
Both **ANIMA** and **MOSS-IMAGE** use **FLOW**.

## Installation

```bash
cd ComfyUI/custom_nodes
git clone [https://github.com/AlteregoWT/wt_euler_accelerator.git](https://github.com/AlteregoWT/wt_euler_accelerator.git)
```

No extra dependencies required.

## Parameters

| Parameter | Options / Range | Default | Description |
| --- | --- | --- | --- |
| `model_type` | `FLOW`, `EPS` | `FLOW` | Model type. |
| `sampler_2` | `ER_SDE`, `DPMPP_SDE` | `ER_SDE` | Second-stage sampler. |
| `order_2` | `1M`, `2M`, `3M` | `3M` | Order of the second-stage sampler. |
| `switch_ratio` | `0.0` – `1.0` | `0.30` | Step ratio before switching to the second stage. |

## Usage

Connect the output (`SAMPLER`) to `SamplerCustom` or `SamplerCustomAdvanced`.

- **Speed & stability:** Use `ER_SDE` `3M` with `switch_ratio` around `0.30`
- **Higher contrast & detail:** Use `DPMPP_SDE` with `3M` (low step counts may cause VAE decoding artifacts or failures)

## License

MIT License
