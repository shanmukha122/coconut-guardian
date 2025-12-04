import torch
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
from PIL import Image
import io
from ultralytics import YOLO
import requests
import warnings
import os

# Suppress warnings
warnings.filterwarnings('ignore')

# Serve built frontend from Vite's dist directory
PROJECT_ROOT = os.path.dirname(os.path.dirname(__file__))
DIST_DIR = os.path.join(PROJECT_ROOT, "dist")
app = Flask(__name__, static_folder=DIST_DIR, static_url_path='')
# Allow Vercel frontend and local testing
CORS(app, origins=["*"])

# --- Weights Download (for remote deployment) ---
WEIGHTS_DIR = os.path.join(os.path.dirname(__file__), "weights")
os.makedirs(WEIGHTS_DIR, exist_ok=True)
WEIGHTS_FILE = os.path.join(WEIGHTS_DIR, "bestcoconutdisease.pt")

# Try to download weights if URL is provided and file doesn't exist
weights_url = os.environ.get("BACKEND_WEIGHTS_URL")
if not os.path.exists(WEIGHTS_FILE) and weights_url:
    print(f"Downloading model weights from {weights_url}...")
    try:
        response = requests.get(weights_url, stream=True)
        response.raise_for_status()
        total_size = int(response.headers.get('content-length', 0))
        downloaded = 0
        with open(WEIGHTS_FILE, 'wb') as f:
            for chunk in response.iter_content(chunk_size=8192):
                if chunk:
                    f.write(chunk)
                    downloaded += len(chunk)
                    if total_size > 0:
                        percent = (downloaded / total_size) * 100
                        print(f"  Progress: {percent:.1f}%", end='\r')
        print(f"\nWeights downloaded successfully to {WEIGHTS_FILE}")
    except Exception as e:
        print(f"Error downloading weights: {e}")

# --- Model Loading ---
# Use downloaded weights if available, otherwise use local file
MODEL_PATH = WEIGHTS_FILE if os.path.exists(WEIGHTS_FILE) else 'bestcoconutdisease.pt'
model = None

try:
    # Monkey patch torch.load to disable weights_only for YOLO models
    _original_torch_load = torch.load
    
    def patched_torch_load(f, *args, **kwargs):
        # For .pt files (PyTorch models), use weights_only=False
        if isinstance(f, str) and f.endswith('.pt'):
            kwargs['weights_only'] = False
        elif hasattr(f, 'name') and f.name.endswith('.pt'):
            kwargs['weights_only'] = False
        return _original_torch_load(f, *args, **kwargs)
    
    torch.load = patched_torch_load
    
    model = YOLO(MODEL_PATH)
    print(f"Ultralytics YOLO model loaded successfully from {MODEL_PATH}!")
    
except FileNotFoundError:
    print(f"Error: Model file not found at {MODEL_PATH}.")
    print("Please set BACKEND_WEIGHTS_URL environment variable or place bestcoconutdisease.pt in the backend folder.")
    model = None
except Exception as e:
    print(f"Error loading model: {e}")
    print("The prediction endpoint will return an error until the model is properly loaded.")
    model = None

# --- Class Names ---
# This is the list you provided.
class_names = ['bud root dropping', 'bud rot', 'gray leaf spot', 'leaf rot', 'stembleeding']


# --- Frontend Routes ---
@app.route('/', methods=['GET'])
def index():
    # Serve the frontend entrypoint
    return send_from_directory(DIST_DIR, 'index.html')


@app.route('/<path:path>', methods=['GET'])
def static_files(path):
    # Serve static files if they exist; otherwise fall back to index.html for SPA routing
    full_path = os.path.join(DIST_DIR, path)
    if os.path.exists(full_path):
        return send_from_directory(DIST_DIR, path)
    return send_from_directory(DIST_DIR, 'index.html')


@app.route('/health', methods=['GET'])
def health():
    """Health check endpoint to verify the backend is running."""
    return jsonify({
        'status': 'ok',
        'model_loaded': model is not None,
        'message': 'Backend is running'
    }), 200


@app.route('/predict', methods=['POST'])
def predict():
    if model is None:
        return jsonify({'error': 'Model not loaded'}), 500
        
    if 'file' not in request.files:
        return jsonify({'error': 'No file part'}), 400

    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'No selected file'}), 400

    try:
        # Read image file
        img_bytes = file.read()
        image = Image.open(io.BytesIO(img_bytes)).convert('RGB')

        # Make a prediction using the YOLO model
        results = model.predict(image)

        # --- CORRECT LOGIC FOR DETECTION MODELS ---
        # Check if any detections were made
        if results and results[0].boxes and len(results[0].boxes) > 0:
            boxes = results[0].boxes
            
            # Find the detection with the highest confidence
            best_conf = 0
            best_cls_index = -1

            for i in range(len(boxes)):
                conf = boxes.conf[i].item()
                if conf > best_conf:
                    best_conf = conf
                    best_cls_index = int(boxes.cls[i].item())

            if best_cls_index != -1:
                predicted_class = class_names[best_cls_index]
                confidence = best_conf
                
                print(f"Prediction: {predicted_class}, Confidence: {confidence}") # Log for debugging
                
                return jsonify({
                    'prediction': predicted_class,
                    'confidence': confidence
                })

        # If no detections are found, return a specific response
        print("No disease detected by the model.")
        return jsonify({
            'prediction': 'No Disease Detected',
            'confidence': 1.0 
        })

    except Exception as e:
        # Log the full error to the terminal for debugging
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

if __name__ == '__main__':
    # Make sure to use a different port than your React app (Vite default is 5173)
    app.run(debug=True, port=5000)
