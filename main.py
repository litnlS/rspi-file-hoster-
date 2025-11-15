# server.py
import os
import subprocess
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import List, Optional
import uvicorn

app = FastAPI()

# Data model for a tool
class Tool(BaseModel):
    name: str
    partition: str
    script: str

tools = {}
processes = {}

# Helper to run shell commands
def run_cmd(cmd):
    result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    if result.returncode != 0:
        raise HTTPException(status_code=500, detail=result.stderr.strip())
    return result.stdout.strip()

@app.get("/devices")
def list_devices():
    # List SD card and USB SSD devices
    return {
        "sd_card": "/dev/mmcblk0",
        "usb_ssd": "/dev/sda"
    }

@app.get("/partitions/{device}")
def list_partitions(device: str):
    output = run_cmd(f"lsblk -ln -o NAME,TYPE {device}")
    partitions = []
    for line in output.splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[1] == "part":
            partitions.append(f"/dev/{parts[0]}")
    return partitions

@app.post("/tools")
def add_tool(tool: Tool):
    if tool.name in tools:
        raise HTTPException(status_code=400, detail="Tool name already exists")
    tools[tool.name] = {"partition": tool.partition, "script": tool.script}
    return {"msg": "Tool added"}

@app.get("/tools", response_model=List[Tool])
def get_tools():
    return [Tool(name=k, partition=v["partition"], script=v["script"]) for k,v in tools.items()]

@app.post("/tools/{name}/run")
def run_tool(name: str):
    if name not in tools:
        raise HTTPException(status_code=404, detail="Tool not found")
    if name in processes:
        raise HTTPException(status_code=400, detail="Tool already running")
    script = tools[name]["script"]
    if not os.path.exists(script):
        raise HTTPException(status_code=400, detail="Script file does not exist")
    proc = subprocess.Popen(["python3", script])
    processes[name] = proc
    return {"msg": f"Tool {name} started"}

@app.post("/tools/{name}/stop")
def stop_tool(name: str):
    if name not in processes:
        raise HTTPException(status_code=400, detail="Tool not running")
    processes[name].terminate()
    processes[name].wait()
    del processes[name]
    return {"msg": f"Tool {name} stopped"}

@app.post("/tools/{name}/force_stop")
def force_stop_tool(name: str):
    if name not in processes:
        raise HTTPException(status_code=400, detail="Tool not running")
    processes[name].kill()
    processes[name].wait()
    del processes[name]
    return {"msg": f"Tool {name} force stopped"}

@app.get("/files/{partition}")
def list_files(partition: str):
    mount_point = f"/mnt/{os.path.basename(partition)}"
    if not os.path.exists(mount_point):
        os.makedirs(mount_point, exist_ok=True)
        run_cmd(f"sudo mount {partition} {mount_point}")
    files = []
    for root, _, filenames in os.walk(mount_point):
        for filename in filenames:
            filepath = os.path.join(root, filename)
            files.append(filepath.replace(mount_point, ""))
    return files

@app.get("/file_content")
def read_file(partition: str, path: str):
    mount_point = f"/mnt/{os.path.basename(partition)}"
    file_path = mount_point + path
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="File not found")
    with open(file_path, "r") as f:
        content = f.read()
    return {"content": content}

@app.post("/file_content")
def write_file(partition: str, path: str, content: str):
    mount_point = f"/mnt/{os.path.basename(partition)}"
    file_path = mount_point + path
    with open(file_path, "w") as f:
        f.write(content)
    return {"msg": "File saved"}

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
