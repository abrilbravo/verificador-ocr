from flask import Flask, request, jsonify
import pytesseract
from PIL import Image, ImageOps, ImageEnhance
import os
import re
import tempfile
import gc

app = Flask(__name__)

@app.route('/health', methods=['GET'])
def health():
    return jsonify({'status': 'ok'})

@app.route('/ocr', methods=['POST'])
def ocr():
    try:
        if 'file' not in request.files:
            return jsonify({'error': 'No se envió archivo'}), 400
        
        file = request.files['file']
        if file.filename == '':
            return jsonify({'error': 'Archivo vacío'}), 400
        
        temp_path = os.path.join(tempfile.gettempdir(), file.filename)
        file.save(temp_path)
        
        imagen = Image.open(temp_path)
        os.remove(temp_path)
        
        imagen = imagen.convert('L')
        
        max_dim = 800
        if max(imagen.size) > max_dim:
            ratio = max_dim / max(imagen.size)
            new_size = (int(imagen.size[0] * ratio), int(imagen.size[1] * ratio))
            imagen = imagen.resize(new_size, Image.NEAREST)
        
        imagen = ImageOps.autocontrast(imagen, cutoff=5)
        imagen = ImageEnhance.Contrast(imagen).enhance(1.5)
        
        config = '--psm 6 --oem 3'
        texto_completo = pytesseract.image_to_string(imagen, lang='spa', config=config)
        
        del imagen
        gc.collect()
        
        if not texto_completo.strip():
            return jsonify({'error': 'No se encontró texto'}), 400
        
        datos = extraer_datos(texto_completo)
        
        return jsonify({
            'success': True,
            'texto': texto_completo,
            'datos': datos
        })
    
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

def extraer_datos(texto):
    datos = {
        "cliente": "",
        "patente": "",
        "orden": "",
        "siniestro": "",
        "modelo": "",
        "remito": "",
        "repuestos": []
    }
    
    m = re.search(r'REMITO\s*(\d{5,6})', texto, re.IGNORECASE)
    if m:
        datos["remito"] = m.group(1)
    
    m = re.search(r'ORDEN\s*(\d{7,8})', texto, re.IGNORECASE)
    if m:
        datos["orden"] = m.group(1)
    
    m = re.search(r'SINIESTRO\s*(\d{2,3}-\d{1,2}-\d{5,7})', texto, re.IGNORECASE)
    if m:
        datos["siniestro"] = m.group(1)
    
    m = re.search(r'MODELO\s*(.+?)(?=\s*PATENTE|\s*$)', texto, re.IGNORECASE | re.DOTALL)
    if m:
        datos["modelo"] = m.group(1).strip()
    
    m = re.search(r'PATENTE\s*([A-Z0-9]+)', texto, re.IGNORECASE)
    if m:
        datos["patente"] = m.group(1).upper()
    
    patron_codigo = re.compile(r'\b([A-Z0-9]{2,4}(?:-[A-Z0-9]{1,6}){1,5})\b')
    codigos_raw = patron_codigo.findall(texto)
    codigos_filtrados = [c for c in codigos_raw if len(c.split('-')) >= 2 and len(c) >= 6]
    
    patron_precio = re.compile(r'(\d{1,3}(?:\.\d{3})*,\d{2})')
    precios_raw = patron_precio.findall(texto)
    
    if len(precios_raw) < len(codigos_filtrados):
        patron_precio2 = re.compile(r'(\d{4,6},\d{2})')
        precios_raw.extend(patron_precio2.findall(texto))
    
    repuestos = []
    for i, codigo in enumerate(codigos_filtrados):
        precio_num = 0.0
        if i < len(precios_raw):
            precio_num = limpiar_precio(precios_raw[i])
        
        repuestos.append({
            "codigo": codigo.upper(),
            "descripcion": "",
            "cantidad": "1.00",
            "precio": str(precio_num),
            "precio_num": precio_num,
            "precio_sin_iva": round(precio_num / 1.21, 2) if precio_num > 0 else 0
        })
    
    datos["repuestos"] = repuestos
    return datos

def limpiar_precio(texto_precio):
    t = texto_precio.strip().replace(' ', '')
    if ',' in t:
        partes = t.split(',')
        parte_entera = ''.join(partes[:-1]).replace('.', '')
        t = parte_entera + '.' + partes[-1]
    else:
        t = t.replace('.', '')
    try:
        return float(t)
    except:
        return 0.0

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5001)
