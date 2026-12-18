from io import BytesIO
from threading import Lock
from flask import request, jsonify, send_file
from PIL import Image, ImageOps

lock = Lock()
Image.MAX_IMAGE_PIXELS = 24_000_000


def register_images(app):
    @app.post('/api/images')
    def convert_images():
        files = request.files.getlist('images')
        layout = request.form.get('layout', '1')
        orientation = request.form.get('orientation', 'portrait')
        fit = request.form.get('fit', 'fit')
        if not 1 <= len(files) <= 20 or layout not in ('1','2','4') or orientation not in ('portrait','landscape') or fit not in ('fit','actual'):
            return jsonify(error='Invalid image settings'), 400
        if not lock.acquire(blocking=False):
            return jsonify(error='Image converter busy; retry shortly'), 429
        sheets = []
        try:
            w,h = (1654,2339) if orientation == 'portrait' else (2339,1654)
            n = int(layout)
            cols,rows = (2,2) if n==4 else ((2,1) if n==2 and orientation=='landscape' else (1,n))
            margin,gap = 70,35
            cw=(w-2*margin-(cols-1)*gap)//cols
            ch=(h-2*margin-(rows-1)*gap)//rows
            for i,f in enumerate(files):
                if i%n==0:
                    sheets.append(Image.new('L',(w,h),255))
                with Image.open(f.stream) as raw:
                    if raw.format not in ('JPEG','PNG','WEBP','BMP','TIFF') or raw.width*raw.height>24_000_000:
                        raise ValueError('Unsupported image or image too large')
                    dpi=raw.info.get('dpi',(96,96))
                    img=ImageOps.exif_transpose(raw).convert('RGBA')
                    white=Image.new('RGBA',img.size,'white'); white.alpha_composite(img)
                    gray=white.convert('L')
                    if fit=='actual':
                        try: dx,dy=[float(x) for x in dpi]; assert 10<=dx<=2400 and 10<=dy<=2400
                        except Exception: dx=dy=96
                        tw,th=max(1,round(gray.width*200/dx)),max(1,round(gray.height*200/dy))
                        if tw>cw or th>ch: raise ValueError('Actual size exceeds the slot; choose Fit instead')
                    else:
                        scale=min(cw/gray.width,ch/gray.height); tw,th=max(1,round(gray.width*scale)),max(1,round(gray.height*scale))
                    gray=gray.resize((tw,th),Image.Resampling.LANCZOS)
                    slot=i%n; x=margin+(slot%cols)*(cw+gap)+(cw-tw)//2; y=margin+(slot//cols)*(ch+gap)+(ch-th)//2
                    sheets[-1].paste(gray,(x,y))
            out=BytesIO(); sheets[0].save(out,format='PDF',resolution=200,save_all=True,append_images=sheets[1:]); out.seek(0)
            return send_file(out,mimetype='application/pdf',download_name='Images.pdf')
        except Exception as e:
            return jsonify(error=str(e) if isinstance(e,ValueError) else 'Unable to convert image'),400
        finally:
            lock.release()
