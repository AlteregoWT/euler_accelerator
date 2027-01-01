import math
from tqdm.auto import trange
import comfy.samplers
from comfy.k_diffusion.sampling import default_noise_sampler

ER_SDE_ETA = 1.0
ER_SDE_S_NOISE = 1.0
ER_SDE_INTEGRATION_POINTS = 200
DPM_PP_ETA = 1.0
DPM_PP_S_NOISE = 1.0

def _er_sde_noise_scaler(x):
    return x * (math.exp(x ** 0.3) + 10.0)


def _er_sde_integrals(t, t0, n=ER_SDE_INTEGRATION_POINTS):
    phi_t = _er_sde_noise_scaler(t)
    phi_0 = _er_sde_noise_scaler(t0)
    r = phi_t / phi_0

    dt = (t0 - t) / n
    int_1 = 0.0
    int_2 = 0.0
    for k in range(n + 1):
        u = t + dt * k
        w = 0.5 if (k == 0 or k == n) else 1.0
        inv_phi = 1.0 / _er_sde_noise_scaler(u)
        int_1 += w * inv_phi
        int_2 += w * (u - t0) * inv_phi
    int_1 *= dt
    int_2 *= dt

    i0 = 1.0 - r
    i1 = (t - t0) + phi_t * int_1
    i2 = (t - t0) ** 2 + 2.0 * phi_t * int_2
    return r, i0, i1, i2

def _dpmpp_sde_moment_series(h, a, k):
    x = -a * h
    term = 1.0 / math.factorial(k + 1)
    total = term
    for m in range(1, 14):
        term *= x / (k + m + 1)
        total += term
    return math.factorial(k) * a * (h ** (k + 1)) * total

def _calc_er_sde_denoised(history, i0, i1, i2, order):
    t0, y0 = history[-1]
    if order == 1 or len(history) < 2 or abs(i0) < 1e-12:
        return y0

    t1, y1 = history[-2]
    u1 = t1 - t0
    if abs(u1) < 1e-8:
        return y0

    alpha = i1 / (i0 * u1)
    if order == 2 or len(history) < 3:
        return (1.0 - alpha) * y0 + alpha * y1

    t2, y2 = history[-3]
    u2 = t2 - t0
    du = u2 - u1
    if abs(u2) < 1e-8 or abs(du) < 1e-8:
        return (1.0 - alpha) * y0 + alpha * y1

    beta = (i2 - u1 * i1) / (i0 * u2)
    w0 = 1.0 - alpha + beta / u1
    w1 = alpha - beta * (1.0 / du + 1.0 / u1)
    w2 = beta / du
    return w0 * y0 + w1 * y1 + w2 * y2


def _euler_ode_step(x, s, s_next, denoised):
    ratio = s_next / s
    return ratio * x + (1.0 - ratio) * denoised


def _er_sde_step(x, sigma_t, sigma_next_t, s, s_next, order, history, noise_sampler, is_flow):
    if s_next >= s:
        return history[-1][1]

    alpha_s = max(1.0 - s, 1e-6) if is_flow else 1.0
    alpha_t = max(1.0 - s_next, 1e-6) if is_flow else 1.0
    lam_s = s / alpha_s
    lam_next = s_next / alpha_t

    r, i0, i1, i2 = _er_sde_integrals(lam_next, lam_s)
    lam_history = [(_sigma_to_er_lambda(sig, is_flow), y) for sig, y in history]
    d_eff = _calc_er_sde_denoised(lam_history, i0, i1, i2, order)

    down_ratio = (alpha_t / alpha_s) * r
    x0_coeff = alpha_t * (1.0 - r)
    s_up = alpha_t * math.sqrt(max(lam_next * lam_next - (lam_s * r) ** 2, 0.0)) * ER_SDE_S_NOISE

    x_next = down_ratio * x + x0_coeff * d_eff
    if s_up > 0.0:
        x_next = x_next + noise_sampler(sigma_t, sigma_next_t) * s_up
    return x_next

def _er_sde_sigma_step(x, sigma_t, sigma_next_t, s, s_next, order, history, noise_sampler, is_flow):
    if s_next >= s:
        return history[-1][1]

    r, i0, i1, i2 = _er_sde_integrals(s_next, s)
    d_eff = _calc_er_sde_denoised(history, i0, i1, i2, order)

    s_down = min(s_next, s * r)
    s_up = math.sqrt(max(s_next * s_next - s_down * s_down, 0.0)) * ER_SDE_S_NOISE

    down_ratio = s_down / s
    if is_flow:
        x0_coeff = (1.0 - s_next) - down_ratio * (1.0 - s)
    else:
        x0_coeff = 1.0 - down_ratio

    x_next = down_ratio * x + x0_coeff * d_eff
    if s_up > 0.0:
        x_next = x_next + noise_sampler(sigma_t, sigma_next_t) * s_up
    return x_next

def _sigma_to_half_log_snr(s, is_flow):
    if is_flow:
        s_safe = min(max(s, 1e-12), 1.0 - 1e-6)
        return math.log((1.0 - s_safe) / s_safe)
    return -math.log(max(s, 1e-12))

def _sigma_to_er_lambda(s, is_flow):
    if is_flow:
        alpha = max(1.0 - s, 1e-6)
        return s / alpha
    return s

def _dpmpp_sde_step(x, sigma_t, sigma_next_t, s, s_next, order, history, noise_sampler, is_flow):
    if s_next >= s:
        return history[-1][1]

    lambda_s = _sigma_to_half_log_snr(s, is_flow)
    lambda_t = _sigma_to_half_log_snr(s_next, is_flow)
    h = lambda_t - lambda_s
    if h <= 0.0:
        return history[-1][1]

    a = 1.0 + DPM_PP_ETA
    h_eta = a * h
    if h_eta < 0.05:
        phi_1 = _dpmpp_sde_moment_series(h, a, 0)
        phi_2 = _dpmpp_sde_moment_series(h, a, 1) / h
        phi_3 = -_dpmpp_sde_moment_series(h, a, 2) / (2.0 * h * h)
    else:
        phi_1 = -math.expm1(-h_eta)
        phi_2 = math.expm1(-h_eta) / h_eta + 1.0
        phi_3 = phi_2 / h_eta - 0.5

    alpha_t = (1.0 - s_next) if is_flow else 1.0
    s_down = s_next * math.exp(-DPM_PP_ETA * h)
    s_up = s_next * math.sqrt(-math.expm1(-2.0 * DPM_PP_ETA * h)) * DPM_PP_S_NOISE
    down_ratio = s_down / s

    t_history = [(_sigma_to_half_log_snr(sig, is_flow), y) for sig, y in history]
    t0, y0 = t_history[-1]

    x_next = down_ratio * x + (alpha_t * phi_1) * y0

    if order == 2 and len(t_history) >= 2:
        t1, y1 = t_history[-2]
        h_last = t0 - t1
        r = h_last / h
        if r > 1e-8:
            d_eff = (1.0 + 1.0 / (2.0 * r)) * y0 - (1.0 / (2.0 * r)) * y1
            x_next = down_ratio * x + (alpha_t * phi_1) * d_eff
    elif order == 3 and len(t_history) >= 3:
        t1, y1 = t_history[-2]
        t2, y2 = t_history[-3]
        h_1 = t0 - t1
        h_2 = t1 - t2
        r0 = h_1 / h
        r1 = h_2 / h
        if r0 > 1e-8 and r1 > 1e-8 and (r0 + r1) > 1e-8:
            d1_0 = (y0 - y1) / r0
            d1_1 = (y1 - y2) / r1
            d1 = d1_0 + (d1_0 - d1_1) * r0 / (r0 + r1)
            d2 = (d1_0 - d1_1) / (r0 + r1)
            x_next = x_next + (alpha_t * phi_2) * d1 - (alpha_t * phi_3) * d2
    elif order == 3 and len(t_history) == 2:
        t1, y1 = t_history[-2]
        h_1 = t0 - t1
        r = h_1 / h
        if r > 1e-8:
            d = (y0 - y1) / r
            x_next = x_next + (alpha_t * phi_2) * d

    if s_up > 0.0:
        x_next = x_next + noise_sampler(sigma_t, sigma_next_t) * s_up
    return x_next

class EulerAccelerator:
    MODEL_TYPE_LIST = ["FLOW", "EPS"]
    SAMPLER_LIST = ["ER_SDE", "DPMPP_SDE", "ER_SDE (Sigma-space)"]
    ORDER_LIST = ["1M", "2M", "3M"]

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "model_type": (cls.MODEL_TYPE_LIST, {"default": "FLOW"}),
                "sampler_2": (cls.SAMPLER_LIST, {"default": "ER_SDE"}),
                "order_2": (cls.ORDER_LIST, {"default": "3M"}),
                "switch_ratio": ("FLOAT", {"default": 0.30, "min": 0.0, "max": 1.0, "step": 0.05}),
            }
        }

    RETURN_TYPES = ("SAMPLER",)
    RETURN_NAMES = ("sampler",)
    FUNCTION = "get_sampler"
    CATEGORY = "WT/Sampler"

    def get_sampler(self, model_type, sampler_2, order_2, switch_ratio):
        ord_map = {"1M": 1, "2M": 2, "3M": 3}
        o2 = ord_map[order_2]
        is_flow = (model_type == "FLOW")

        def sampler_fn(model, x, sigmas, extra_args=None, callback=None, disable=None, noise_sampler=None):
            extra_args = {} if extra_args is None else extra_args
            s_in = x.new_ones([x.shape[0]])
            total_steps = len(sigmas) - 1
            switch_step = round(total_steps * switch_ratio)

            if noise_sampler is None:
                noise_sampler = extra_args.get("noise_sampler") or default_noise_sampler(x)

            history = []

            for i in trange(total_steps, disable=disable):
                sigma_t = sigmas[i]
                sigma_next_t = sigmas[i + 1]
                s = sigma_t.item()
                s_next = sigma_next_t.item()
                if s == 0.0:
                    continue

                denoised = model(x, sigma_t * s_in, **extra_args)

                if callback is not None:
                    callback({"x": x, "i": i, "sigma": sigma_t, "sigma_hat": sigma_t, "denoised": denoised})

                if s_next == 0.0:
                    x = denoised
                    continue

                history.append((s, denoised))
                if len(history) > 3:
                    history.pop(0)

                if i < switch_step:
                    x = _euler_ode_step(x, s, s_next, denoised)
                elif sampler_2 == "ER_SDE":
                    x = _er_sde_step(
                        x, sigma_t, sigma_next_t, s, s_next, o2, history, noise_sampler, is_flow
                    )
                elif sampler_2 == "ER_SDE (Sigma-space)":
                    x = _er_sde_sigma_step(
                        x, sigma_t, sigma_next_t, s, s_next, o2, history, noise_sampler, is_flow
                    )
                elif sampler_2 == "DPMPP_SDE":
                    x = _dpmpp_sde_step(
                        x, sigma_t, sigma_next_t, s, s_next, o2, history, noise_sampler, is_flow
                    )

            return x

        return (comfy.samplers.KSAMPLER(sampler_fn),)
