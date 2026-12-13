from PIL import Image, ImageDraw
im = Image.new("RGB", (420, 220), "white")
d = ImageDraw.Draw(im)
d.rectangle([20, 20, 120, 120], fill="#e8453c")      # 红方块
d.ellipse([140, 20, 240, 120], fill="#2f7de1")       # 蓝圆
d.text((30, 150), "QWEN-8848 TUANGO", fill="black")  # 底部文字
d.text((260, 60), "25", fill="black")
im.save(r"<repo>\qqbot\out\vision-test.png")
print("saved", im.size)