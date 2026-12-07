"""Pick which GPUs PyTorch should see, before torch is imported in the main process.

Why: on AMD ROCm (Windows), having an unsupported GPU visible - typically the
CPU's integrated Radeon (e.g. gfx1036) - makes kernels fail on *every* device
("device kernel image is invalid"), even the supported discrete card. So we
probe the devices in a throwaway subprocess, then hide unsupported ones via
HIP_VISIBLE_DEVICES / CUDA_VISIBLE_DEVICES before the real torch import.

- AMD (ROCm): decided from the architecture list only. Launching a kernel in
  the probe would fail on every device while the integrated GPU is visible.
- NVIDIA (CUDA): decided by running a tiny calculation on each GPU. Name
  matching is unreliable there: builds list architectures like "sm_120a" or
  "sm_100f", and a GPU can also run code built for an older minor version or
  PTX, so an exact "sm_120" lookup wrongly rejected an RTX 5070 (1.0.2).

Run directly to see what was found:  python gpu_select.py
"""
import json
import os
import re
import subprocess
import sys

VISIBILITY_VARS = ("HIP_VISIBLE_DEVICES", "CUDA_VISIBLE_DEVICES", "ROCR_VISIBLE_DEVICES")


def _cc(arch: str):
    """'sm_120a' / 'compute_120' / 'sm_100f' -> ('sm', 120); None if unrecognised."""
    m = re.fullmatch(r"(sm|compute)_(\d+)[a-z]?", arch)
    return (m.group(1), int(m.group(2))) if m else None


def cuda_arch_supported(arch_list, major: int, minor: int) -> bool:
    """Whether a CUDA build for `arch_list` should have code for a device of capability major.minor.

    Same rule as PyTorch's own warning: compiled code (sm_XY) runs on devices of the same
    major version with an equal or newer minor; PTX (compute_XY) is JIT-compiled for any
    device of that capability or newer.
    """
    if not arch_list:
        return True
    device = major * 10 + minor
    for arch in arch_list:
        parsed = _cc(arch)
        if not parsed:
            continue
        kind, code = parsed
        if kind == "sm" and code // 10 == major and code % 10 <= minor:
            return True
        if kind == "compute" and code <= device:
            return True
    return False


def _cuda_kernel_runs(torch, index: int):
    """Run a tiny calculation on one NVIDIA GPU. Returns None if it works, else the error text."""
    try:
        x = torch.arange(16, dtype=torch.float32, device=f"cuda:{index}")
        if float((x * 2).sum().item()) != 240.0:
            return "wrong result from a test calculation"
        torch.cuda.synchronize(index)
        return None
    except Exception as e:  # e.g. "no kernel image is available for execution on the device"
        return str(e).strip().splitlines()[0][:300]


def check_device(torch, index: int, props):
    """(usable, reason) for one device. The reason explains a "not usable"."""
    if getattr(props, "is_integrated", False):
        return False, "integrated graphics"
    arch_list = torch.cuda.get_arch_list()
    arch = getattr(props, "gcnArchName", None)
    if arch:  # ROCm, e.g. "gfx1102" or "gfx1102:sramecc-:xnack-"
        base = arch.split(":")[0]
        if not arch_list or base in arch_list:
            return True, ""
        return False, f"{base} is not supported by this PyTorch build"
    error = _cuda_kernel_runs(torch, index)
    if error is None:
        return True, ""
    if not cuda_arch_supported(arch_list, props.major, props.minor):
        return False, f"compute capability {props.major}.{props.minor} is not supported by this PyTorch build ({error})"
    return False, f"test calculation failed: {error}"


def _probe():
    import torch
    info = {
        "torch": torch.__version__,
        "cuda": getattr(torch.version, "cuda", None),
        "hip": getattr(torch.version, "hip", None),
        "arch_list": [],
        "devices": [],
    }
    if torch.cuda.is_available():
        info["arch_list"] = torch.cuda.get_arch_list()
        for i in range(torch.cuda.device_count()):
            p = torch.cuda.get_device_properties(i)
            usable, reason = check_device(torch, i, p)
            info["devices"].append({
                "index": i, "name": p.name, "usable": usable, "reason": reason,
                "arch": getattr(p, "gcnArchName", None) or f"sm_{p.major}{p.minor}",
                "memory_gb": round(p.total_memory / 1024 ** 3, 1)})
    return info


def describe_build(info) -> str:
    backend = f"ROCm {info['hip']}" if info.get("hip") else (f"CUDA {info['cuda']}" if info.get("cuda") else "CPU only")
    archs = " ".join(info.get("arch_list") or []) or "-"
    return f"PyTorch {info.get('torch')} ({backend}); built for: {archs}"


def restrict_to_usable_gpus(verbose=True):
    """Set *_VISIBLE_DEVICES so torch only sees usable GPUs. Must run before `import torch`."""
    if "torch" in sys.modules:
        raise RuntimeError("restrict_to_usable_gpus() must be called before torch is imported")
    chosen = [v for v in VISIBILITY_VARS if v in os.environ]
    if chosen:
        if verbose:
            print(f"GPU selection left to {chosen[0]}={os.environ[chosen[0]]} (set on this PC).")
        return  # user already chose; respect it
    try:
        out = subprocess.run([sys.executable, os.path.abspath(__file__), "--json"],
                             capture_output=True, text=True, timeout=300, check=True).stdout
        info = json.loads(out.strip().splitlines()[-1])
    except Exception as e:
        if verbose:
            print(f"GPU probe failed ({e}); letting PyTorch use its defaults.")
        return

    devices = info["devices"]
    if verbose:
        print(describe_build(info))
        for d in devices:
            state = "usable" if d["usable"] else f"NOT usable: {d['reason']}"
            print(f"GPU {d['index']}: {d['name']} ({d['arch']}, {d['memory_gb']} GB) - {state}")
    usable = [d["index"] for d in devices if d["usable"]]
    if not devices or len(usable) == len(devices):
        return
    if verbose:
        for d in devices:
            if not d["usable"]:
                print(f"Hiding unsupported GPU from PyTorch: {d['name']}")
    value = ",".join(map(str, usable)) if usable else "-1"
    os.environ["HIP_VISIBLE_DEVICES" if info["hip"] else "CUDA_VISIBLE_DEVICES"] = value


if __name__ == "__main__":
    result = _probe()
    if "--json" in sys.argv:
        print(json.dumps(result))
    else:
        print(describe_build(result))
        for d in result["devices"]:
            state = "usable" if d["usable"] else f"NOT usable ({d['reason']})"
            print(f"[{d['index']}] {d['name']}  {d['arch']}  {d['memory_gb']} GB  {state}")
        if not result["devices"]:
            print("No GPU visible to PyTorch (CPU mode).")
