import cv2
import numpy as np
import os
import pickle
import base64
from io import BytesIO
from PIL import Image

FACE_DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'face_data')
MODEL_PATH = os.path.join(FACE_DATA_DIR, 'face_model.yml')
LABELS_PATH = os.path.join(FACE_DATA_DIR, 'labels.pkl')

face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml')

def get_recognizer():
    recognizer = cv2.face.LBPHFaceRecognizer_create()
    return recognizer

def preprocess_face(image_array):
    gray = cv2.cvtColor(image_array, cv2.COLOR_BGR2GRAY) if len(image_array.shape) == 3 else image_array
    faces = face_cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(60, 60))
    return gray, faces

def save_face_samples(user_id, image_data_list):
    """Save face samples for a student. image_data_list = list of base64 strings."""
    user_dir = os.path.join(FACE_DATA_DIR, str(user_id))
    os.makedirs(user_dir, exist_ok=True)

    saved = 0
    for i, b64_img in enumerate(image_data_list):
        try:
            img_bytes = base64.b64decode(b64_img.split(',')[1] if ',' in b64_img else b64_img)
            img = Image.open(BytesIO(img_bytes)).convert('RGB')
            img_array = np.array(img)
            img_bgr = cv2.cvtColor(img_array, cv2.COLOR_RGB2BGR)
            gray, faces = preprocess_face(img_bgr)

            for (x, y, w, h) in faces:
                face_roi = gray[y:y+h, x:x+w]
                face_roi = cv2.resize(face_roi, (200, 200))
                save_path = os.path.join(user_dir, f'face_{i}.jpg')
                cv2.imwrite(save_path, face_roi)
                saved += 1
                break  # one face per image
        except Exception as e:
            print(f"Error saving face sample {i}: {e}")

    if saved > 0:
        retrain_model()
    return saved

def retrain_model():
    """Retrain the LBPH model with all registered faces."""
    faces = []
    labels = []
    label_map = {}  # label_int -> user_id

    label_int = 0
    for user_id_str in os.listdir(FACE_DATA_DIR):
        user_dir = os.path.join(FACE_DATA_DIR, user_id_str)
        if not os.path.isdir(user_dir):
            continue
        try:
            user_id = int(user_id_str)
        except ValueError:
            continue

        label_map[label_int] = user_id
        for fname in os.listdir(user_dir):
            if fname.endswith('.jpg'):
                img_path = os.path.join(user_dir, fname)
                img = cv2.imread(img_path, cv2.IMREAD_GRAYSCALE)
                if img is not None:
                    img = cv2.resize(img, (200, 200))
                    faces.append(img)
                    labels.append(label_int)
        label_int += 1

    if len(faces) > 0:
        recognizer = get_recognizer()
        recognizer.train(faces, np.array(labels))
        recognizer.save(MODEL_PATH)
        with open(LABELS_PATH, 'wb') as f:
            pickle.dump(label_map, f)
        print(f"Model trained with {len(faces)} samples, {len(label_map)} students")
        return True
    return False

def recognize_face_from_base64(b64_img, confidence_threshold=75):
    """
    Returns list of recognized student IDs from a single image.
    confidence_threshold: lower = stricter (LBPH confidence is distance, lower = better match)
    """
    if not os.path.exists(MODEL_PATH) or not os.path.exists(LABELS_PATH):
        return []

    try:
        recognizer = get_recognizer()
        recognizer.read(MODEL_PATH)
        with open(LABELS_PATH, 'rb') as f:
            label_map = pickle.load(f)
    except Exception as e:
        print(f"Error loading model: {e}")
        return []

    try:
        img_bytes = base64.b64decode(b64_img.split(',')[1] if ',' in b64_img else b64_img)
        img = Image.open(BytesIO(img_bytes)).convert('RGB')
        img_array = np.array(img)
        img_bgr = cv2.cvtColor(img_array, cv2.COLOR_RGB2BGR)
        gray, faces = preprocess_face(img_bgr)
    except Exception as e:
        print(f"Error processing image: {e}")
        return []

    recognized = []
    for (x, y, w, h) in faces:
        face_roi = gray[y:y+h, x:x+w]
        face_roi = cv2.resize(face_roi, (200, 200))
        label, confidence = recognizer.predict(face_roi)
        print(f"Predicted label={label}, confidence={confidence:.1f}")
        if confidence < confidence_threshold:
            user_id = label_map.get(label)
            if user_id and user_id not in recognized:
                recognized.append(user_id)

    return recognized

def detect_faces_in_frame(b64_img):
    """Returns annotated image with boxes + count of detected faces."""
    try:
        img_bytes = base64.b64decode(b64_img.split(',')[1] if ',' in b64_img else b64_img)
        img = Image.open(BytesIO(img_bytes)).convert('RGB')
        img_array = np.array(img)
        img_bgr = cv2.cvtColor(img_array, cv2.COLOR_RGB2BGR)
        gray, faces = preprocess_face(img_bgr)

        for (x, y, w, h) in faces:
            cv2.rectangle(img_bgr, (x, y), (x+w, y+h), (0, 255, 0), 2)

        _, buffer = cv2.imencode('.jpg', img_bgr)
        annotated_b64 = 'data:image/jpeg;base64,' + base64.b64encode(buffer).decode()
        return annotated_b64, len(faces)
    except Exception as e:
        print(f"Error detecting faces: {e}")
        return b64_img, 0

def is_model_trained():
    return os.path.exists(MODEL_PATH) and os.path.exists(LABELS_PATH)
