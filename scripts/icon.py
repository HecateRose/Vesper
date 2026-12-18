"""Vesper monogram. A solid folded V with no seam down the right stroke."""
from PIL import Image, ImageDraw

n=1024
im=Image.new("RGBA",(n,n))
mask=Image.new("L",(n,n),0)
ImageDraw.Draw(mask).rounded_rectangle((30,30,994,994),radius=204,fill=255)
paint=ImageDraw.Draw(im)
for y in range(n):
    t=y/(n-1)
    color=tuple(round(a+(b-a)*t) for a,b in zip((42,172,251),(10,92,200)))
    paint.line((0,y,n,y),fill=(*color,255))
im.putalpha(mask)
def points(data):
    return [(round(116+x*22),round(210+y*22)) for x,y in data]
# The complete base extends under the highlight so smaller icon sizes never
# show the transparent diagonal that appeared in 0.7.
paint.polygon(points([(0,2),(10,2),(18,18),(26,2),(36,2),(21.8,29),(14.2,29)]),fill="white")
paint.polygon(points([(18,18),(26,2),(36,2),(21.8,29)]),fill="#bcf0ff")
paint.polygon(points([(18,18),(21.8,29),(14.2,29)]),fill="#e0f7ff")
im=im.resize((256,256),Image.Resampling.LANCZOS)
im.save("engine/icon.png")
im.save("src-tauri/icon.png")
im.save("src-tauri/icon.ico",sizes=[(k,k) for k in (16,20,24,32,40,48,64,128,256)])