"""Generate only original synthetic demo geometry, never user assets."""
from pathlib import Path
import json,struct,zlib,zipfile
CUBE_VERTS=[(-1,-1,-1),(1,-1,-1),(1,1,-1),(-1,1,-1),(-1,-1,1),(1,-1,1),(1,1,1),(-1,1,1)]
CUBE_FACES=[(0,2,1),(0,3,2),(4,5,6),(4,6,7),(0,1,5),(0,5,4),(1,2,6),(1,6,5),(2,3,7),(2,7,6),(3,0,4),(3,4,7)]
PYRAMID_VERTS=[(-1,0,-1),(1,0,-1),(1,0,1),(-1,0,1),(0,2,0)]
PYRAMID_FACES=[(0,1,2),(0,2,3),(0,4,1),(1,4,2),(2,4,3),(3,4,0)]
def stl(verts,faces):
 lines=['solid demo']
 for face in faces:
  lines+=['facet normal 0 0 0','outer loop']+['vertex {} {} {}'.format(*verts[i]) for i in face]+['endloop','endfacet']
 return ('\n'.join(lines)+'\nendsolid demo\n').encode()
def gltf(verts,faces):
 points=[verts[i] for f in faces for i in f];binary=b''.join(struct.pack('<fff',*v) for v in points)
 doc={'asset':{'version':'2.0','generator':'Synthetic demo'},'scene':0,'scenes':[{'nodes':[0]}],'nodes':[{'mesh':0}],'meshes':[{'primitives':[{'attributes':{'POSITION':0}}]}],'buffers':[{'byteLength':len(binary)}],'bufferViews':[{'buffer':0,'byteOffset':0,'byteLength':len(binary),'target':34962}],'accessors':[{'bufferView':0,'componentType':5126,'count':len(points),'type':'VEC3','min':[min(v[n] for v in points) for n in range(3)],'max':[max(v[n] for v in points) for n in range(3)]}]}
 return doc,binary
def png():
 w=h=96;data=b''.join(b'\0'+b''.join(bytes((70+x,120+y,115,255)) for x in range(w)) for y in range(h))
 def chunk(name,body):return struct.pack('>I',len(body))+name+body+struct.pack('>I',zlib.crc32(name+body)&0xffffffff)
 return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',w,h,8,6,0,0,0))+chunk(b'IDAT',zlib.compress(data))+chunk(b'IEND',b'')
def create_demo(root):
 root=Path(root);root.mkdir(parents=True,exist_ok=True)
 def write(name,data):
  p=root/name;p.parent.mkdir(parents=True,exist_ok=True)
  if not p.exists():p.write_bytes(data)
 cube=stl(CUBE_VERTS,CUBE_FACES);write('Cube.stl',cube);write('copies/Cube-copy.stl',cube)
 write('Cube.obj',('\n'.join(['v {} {} {}'.format(*v) for v in CUBE_VERTS]+['f {} {} {}'.format(*(i+1 for i in f)) for f in CUBE_FACES])+'\n').encode())
 doc,binary=gltf(PYRAMID_VERTS,PYRAMID_FACES);raw=json.dumps(doc,separators=(',',':')).encode();raw+=b' '*((-len(raw))%4);binary+=b'\0'*((-len(binary))%4)
 write('Pyramid.glb',struct.pack('<III',0x46546c67,2,12+8+len(raw)+8+len(binary))+struct.pack('<II',len(raw),0x4e4f534a)+raw+struct.pack('<II',len(binary),0x004e4942)+binary)
 doc['buffers'][0]['uri']='mesh.bin';write('scene/Scene.gltf',json.dumps(doc).encode());write('scene/mesh.bin',binary)
 ply='ply\nformat ascii 1.0\nelement vertex 5\nproperty float x\nproperty float y\nproperty float z\nelement face 6\nproperty list uchar int vertex_indices\nend_header\n'+'\n'.join('{} {} {}'.format(*v) for v in PYRAMID_VERTS)+'\n'+'\n'.join('3 {} {} {}'.format(*f) for f in PYRAMID_FACES)+'\n';write('Pyramid.ply',ply.encode())
 xml='<?xml version="1.0" encoding="UTF-8"?><model unit="millimeter" xml:lang="en-US" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02"><resources><object id="1" type="model"><mesh><vertices>'+''.join('<vertex x="{}" y="{}" z="{}"/>'.format(*v) for v in CUBE_VERTS)+'</vertices><triangles>'+''.join('<triangle v1="{}" v2="{}" v3="{}"/>'.format(*f) for f in CUBE_FACES)+'</triangles></mesh></object></resources><build><item objectid="1"/></build></model>'
 if not (root/'Cube.3mf').exists():
  with zipfile.ZipFile(root/'Cube.3mf','w',zipfile.ZIP_DEFLATED) as z:
   z.writestr('3D/3dmodel.model',xml);z.writestr('[Content_Types].xml','<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/></Types>');z.writestr('_rels/.rels','<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>')
 write('previews/Color-swatch.png',png());return root
if __name__=='__main__':create_demo(Path(__file__).resolve().parents[1]/'demo')
