"""The files of the background blur's model: the weights of IS-Net, `isnet-general-use` under
Apache-2.0, which a release of rembg publishes, and a graph for each input of BACKGROUND_BLUR_MODEL,
which reads them (app/background_blur/prepare.py).

It imports nothing of the app, because the image's build stage runs `prepare.py` with the `onnx`
package alone.
"""

from pathlib import Path
from typing import Literal

# Where the weights come from, and their SHA-256, which `prepare.py` checks. The Dockerfile's ADD
# names the same address and checksum, and the build runs `prepare.py` on what it downloaded.
WEIGHTS_URL = "https://github.com/danielgatis/rembg/releases/download/v0.0.0/isnet-general-use.onnx"
WEIGHTS_SHA256 = "60920e99c45464f2ba57bee2ad08c919a52bbf852739e96947fbb4358c0d964a"

# The values of BACKGROUND_BLUR_MODEL: a model by the side of its input in pixels, or none
BackgroundBlurModel = Literal["isnet-1024", "isnet-768", "isnet-640", "off"]
INPUT_SIZES: dict[BackgroundBlurModel, int] = {
    "isnet-1024": 1024,
    "isnet-768": 768,
    "isnet-640": 640,
}

# The input that the export froze its resizes for
EXPORTED_SIZE = 1024
# The weights, which every graph reads as its external data, from the graph's own folder
WEIGHTS_FILE = "isnet.weights"
# backend/models/ in development, which git ignores, and /app/models/ in the image
MODEL_DIR = Path(__file__).resolve().parents[2] / "models"


def graph_file(model: BackgroundBlurModel) -> str:
    """The name of the model's graph in MODEL_DIR, such as `isnet-768.onnx`."""
    return f"{model}.onnx"
