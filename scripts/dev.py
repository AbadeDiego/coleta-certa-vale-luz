"""Entry point for local preview (accepts the preview daemon's host/port flags)."""
import argparse,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
import uvicorn
parser=argparse.ArgumentParser()
parser.add_argument('--host',default='127.0.0.1')
parser.add_argument('--port',type=int,default=8000)
parser.add_argument('--strictPort',action='store_true')
args=parser.parse_args()
uvicorn.run('app.main:app',host=args.host,port=args.port)
