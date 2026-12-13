from PIL import Image
src = r"<repo>\qqbot\out\waylay-qr.png"
dst = r"<repo>\qqbot\out\waylay-qr-big.png"
im = Image.open(src).convert("RGB")
print("orig", im.size)
im = im.resize((im.width * 4, im.height * 4), Image.NEAREST)
im.save(dst)
print("saved", im.size, dst)
