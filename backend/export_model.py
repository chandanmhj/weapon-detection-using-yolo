"""Export trained weights to a faster runtime.

  python export_model.py onnx       # works everywhere with onnxruntime (good CPU speedup)
  python export_model.py openvino   # best on Intel CPUs
  python export_model.py engine     # TensorRT, NVIDIA GPUs only

Then point SV_MODEL_PATH at the exported file / folder.
"""
import sys

import config
from ultralytics import YOLO

fmt = sys.argv[1] if len(sys.argv) > 1 else "onnx"
src = config.MODEL_PATH if config.MODEL_PATH.exists() else config.FALLBACK_MODEL
out = YOLO(str(src)).export(format=fmt, imgsz=config.IMGSZ, half=(fmt == "engine"), simplify=True)
print("Exported to:", out, "\nNow set SV_MODEL_PATH to that path.")
