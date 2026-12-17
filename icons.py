from PIL import Image
im=Image.open('companion.png').convert('RGBA')
im.save('companion.ico',sizes=[(i,i) for i in (16,32,48,64,128,256)])
im.save('companion.icns',format='ICNS')
