# Pemberitahuan pihak ketiga

SafeKTP menyertakan komponen berikut:

- **YuNet face detector** (`src/safektp/models/face_detection_yunet_2023mar.onnx`) dari
  [OpenCV Zoo](https://github.com/opencv/opencv_zoo), dilisensikan di bawah
  [Apache License 2.0](https://www.apache.org/licenses/LICENSE-2.0). Hak cipta milik
  para kontributor OpenCV Zoo / penulis YuNet.
- **Model RapidOCR (PaddleOCR via ONNX)** yang ikut di paket `rapidocr_onnxruntime`,
  dilisensikan di bawah Apache License 2.0.
