"""Signal classification.

Phase 1: a bandwidth + band-plan heuristic so the UI has labels on day one.
Phase 3: drop in a TensorRT / ONNX modulation-recognition model (e.g. trained
on RadioML-style data) by pointing ALBATROSS_MODEL at the .onnx file; the
`Classifier.model_classify` hook receives the channelised IQ.
"""
import os
from .bandplan import label


def heuristic(bw_hz: float) -> str:
    if bw_hz < 1.5e3:
        return "CW / carrier"
    if bw_hz < 4e3:
        return "SSB / narrow digital"
    if bw_hz < 20e3:
        return "NFM / data"
    if bw_hz < 60e3:
        return "wide data"
    if bw_hz < 300e3:
        return "WFM broadcast"
    return "wideband (TV/LTE/spread)"


class Classifier:
    def __init__(self, bands):
        self.bands = bands
        self.model = None
        path = os.environ.get("ALBATROSS_MODEL")
        if path:
            try:
                import onnxruntime as ort  # type: ignore
                prov = ["TensorrtExecutionProvider", "CUDAExecutionProvider", "CPUExecutionProvider"]
                self.model = ort.InferenceSession(path, providers=prov)
            except Exception as e:  # keep running without the model
                print(f"[albatross] model not loaded: {e}")

    def __call__(self, det: dict) -> dict:
        det["kind"] = heuristic(det["bw"])
        det["band"] = label(det["freq"], self.bands)
        return det
