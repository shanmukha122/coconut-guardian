import torch
from flask import Flask, request, jsonify
from flask_cors import CORS
from PIL import Image
import io
from ultralytics import YOLO
import requests
import warnings

# Suppress warnings
warnings.filterwarnings('ignore')

app = Flask(__name__)
CORS(app)  # Allow all origins for development

# --- Model Loading ---
# IMPORTANT: Move your 'bestcoconutdisease.pt' file into the 'backend' folder.
MODEL_PATH = 'bestcoconutdisease.pt'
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
    print("Ultralytics YOLO model loaded successfully!")
    
except FileNotFoundError:
    print(f"Error: Model file '{MODEL_PATH}' not found in the backend folder.")
    print("Please ensure 'bestcoconutdisease.pt' is in the same directory as app.py")
    model = None
except Exception as e:
    print(f"Error loading model: {e}")
    print("The prediction endpoint will return an error until the model is properly loaded.")
    model = None

# --- Class Names ---
# This is the list you provided.
class_names = ['bud root dropping', 'bud rot', 'gray leaf spot', 'leaf rot', 'stembleeding']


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
