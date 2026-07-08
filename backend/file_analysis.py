from fastapi import FastAPI, UploadFile, File, HTTPException, Depends, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.security import OAuth2PasswordBearer
import pandas as pd
import numpy as np
import io
import redis
import sqlite3
from passlib.context import CryptContext
from jose import JWTError, jwt
from datetime import datetime, timedelta
import json

# ===================== 基础配置 =====================
app = FastAPI(title="九州观测阁-多用户版表格可视化平台")
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
SECRET_KEY = "your-secret-key-2026-visual-platform-xxx"
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 120
# 新增：单文件最大限制 10MB
MAX_UPLOAD_SIZE = 400 * 1024 * 1024
REDIS_EXPIRE_SEC = 3600

# CORS跨域
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory="."), name="static")
redis_client = redis.Redis(host="127.0.0.1", port=6379, db=0, decode_responses=True)
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/login")

# ===================== 数据库初始化：用户表 + 操作日志表 =====================
def init_user_db():
    conn = sqlite3.connect("user_account.db")
    cursor = conn.cursor()
    # 用户表新增 role 字段：admin / user
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        hashed_password TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT 'user',
        create_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    ''')
    # 新增操作日志表
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT NOT NULL,
        operate_type TEXT NOT NULL,
        file_name TEXT,
        client_ip TEXT NOT NULL,
        operate_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    ''')
    conn.commit()
    conn.close()

init_user_db()

# 日志写入公共函数
def write_operate_log(username: str, operate_type: str, file_name: str, client_ip: str):
    conn = sqlite3.connect("user_account.db")
    cursor = conn.cursor()
    cursor.execute('''
    INSERT INTO operation_logs (username, operate_type, file_name, client_ip)
    VALUES (?,?,?,?)
    ''', (username, operate_type, file_name, client_ip))
    conn.commit()
    conn.close()

# 密码工具
def verify_password(plain_password, hashed_password):
    return pwd_context.verify(plain_password, hashed_password)

def get_password_hash(password):
    return pwd_context.hash(password)

def create_access_token(data: dict):
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt

# ===================== 双层鉴权依赖：区分普通用户、管理员 =====================
async def get_current_user(token: str = Depends(oauth2_scheme)) -> dict:
    credentials_exception = HTTPException(
        status_code=401, detail="登录失效，请重新登录", headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username: str = payload.get("sub")
        user_role: str = payload.get("role")
        if username is None:
            raise credentials_exception
        return {"username": username, "role": user_role}
    except JWTError:
        raise credentials_exception

# 管理员专属鉴权依赖
async def get_admin_user(user_info: dict = Depends(get_current_user)):
    if user_info["role"] != "admin":
        raise HTTPException(status_code=403, detail="权限不足，仅管理员可访问该接口")
    return user_info

# ===================== 页面路由 =====================
@app.get("/")
async def index_redirect(request: Request):
    token = request.cookies.get("access_token")
    if not token:
        return RedirectResponse(url="/static/login.html")
    try:
        jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return FileResponse("front.html")
    except JWTError:
        return RedirectResponse(url="/static/login.html")

@app.get("/register")
async def register_page():
    return FileResponse("register.html")

# ===================== 用户注册登录接口 =====================
@app.post("/api/register")
async def register(username: str, password: str):
    conn = sqlite3.connect("user_account.db")
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM users WHERE username=?", (username,))
    exist = cursor.fetchone()
    if exist:
        conn.close()
        raise HTTPException(status_code=400, detail="用户名已被注册")
    # 普通用户默认角色 user，管理员账号需要手动在数据库插入
    hashed_pwd = get_password_hash(password)
    cursor.execute("INSERT INTO users (username, hashed_password) VALUES (?,?)", (username, hashed_pwd))
    conn.commit()
    conn.close()
    return {"code": 200, "msg": "注册成功，请前往登录页"}

@app.post("/api/login")
async def login(username: str, password: str):
    conn = sqlite3.connect("user_account.db")
    cursor = conn.cursor()
    cursor.execute("SELECT hashed_password, role FROM users WHERE username=?", (username,))
    row = cursor.fetchone()
    conn.close()
    if not row or not verify_password(password, row[0]):
        raise HTTPException(status_code=401, detail="用户名或密码错误")
    access_token = create_access_token(data={"sub": username, "role": row[1]})
    return {"access_token": access_token, "token_type": "bearer", "role": row[1]}

# ===================== 管理员专属接口：查询全量操作日志 =====================
@app.get("/api/admin/get_all_logs")
async def get_all_operate_logs(admin_info: dict = Depends(get_admin_user)):
    conn = sqlite3.connect("user_account.db")
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM operation_logs ORDER BY operate_time DESC")
    logs = cursor.fetchall()
    columns = [desc[0] for desc in cursor.description]
    log_list = [dict(zip(columns, item)) for item in logs]
    conn.close()
    return {"code": 200, "data": log_list}

# ===================== 表格解析公共函数 =====================
def judge_column_type(series: pd.Series) -> str:
    valid_data = series.dropna()
    if len(valid_data) == 0:
        return "invalid"
    convert_success = 0
    for val in valid_data:
        try:
            float(val)
            convert_success += 1
        except (ValueError, TypeError):
            continue
    ratio = convert_success / len(valid_data)
    return "num" if ratio >= 0.6 else "str"

# ===================== 文件上传接口：新增大小限制 + 写入操作日志 =====================
@app.post("/api/upload_and_analysis")
async def upload_file(
    request: Request,
    file: UploadFile = File(...),
    current_user: dict = Depends(get_current_user)
):
    username = current_user["username"]
    client_ip = request.client.host
    # 限制文件大小
    file_bytes = await file.read()
    if len(file_bytes) > MAX_UPLOAD_SIZE:
        raise HTTPException(status_code=413, detail=f"文件过大，最大允许上传 {MAX_UPLOAD_SIZE//1024//1024}MB")
    suffix = file.filename.split(".")[-1].lower()
    if suffix not in ["csv", "xlsx", "xls"]:
        raise HTTPException(status_code=400, detail="仅支持 csv / xlsx / xls 格式文件")

    buffer = io.BytesIO(file_bytes)
    try:
        if suffix == "csv":
            df = pd.read_csv(buffer, dtype=str)
        else:
            df = pd.read_excel(buffer, dtype=str)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"文件解析失败：{str(e)}")

    header_info = []
    for col_idx, col_name in enumerate(df.columns):
        col_series = df[col_name]
        col_type = judge_column_type(col_series)
        header_info.append({
            "col_name": str(col_name),
            "col_type": col_type,
            "index": col_idx
        })

    clean_rows = []
    for _, row in df.iterrows():
        row_arr = []
        for idx, cell_val in enumerate(row):
            col_info = header_info[idx]
            val = str(cell_val).strip()
            if val in ("", "nan"):
                row_arr.append(None)
            elif col_info["col_type"] == "num":
                try:
                    row_arr.append(float(val))
                except:
                    row_arr.append(None)
            else:
                row_arr.append(val)
        clean_rows.append(row_arr)

    # Redis 按用户名隔离存储
    redis_key = f"user_table:{username}"
    redis_data = json.dumps({
        "headers": header_info,
        "clean_data": clean_rows
    })
    redis_client.setex(redis_key, REDIS_EXPIRE_SEC, redis_data)

    # 写入上传文件操作日志
    write_operate_log(
        username=username,
        operate_type="上传表格文件",
        file_name=file.filename,
        client_ip=client_ip
    )

    invalid_cols = [h["col_name"] for h in header_info if h["col_type"] == "invalid"]
    warn_text = f"警告：无有效数据的空列已忽略：{','.join(invalid_cols)}" if invalid_cols else ""
    return {
        "code": 200,
        "headers": header_info,
        "total_rows": len(clean_rows),
        "warning": warn_text
    }

@app.get("/api/get_clean_table_data")
async def get_table_data(current_user: dict = Depends(get_current_user)):
    username = current_user["username"]
    redis_key = f"user_table:{username}"
    cache_data = redis_client.get(redis_key)
    if not cache_data:
        raise HTTPException(status_code=400, detail="请先上传表格文件，或缓存已过期")
    data = json.loads(cache_data)
    return {
        "code": 200,
        "headers": data["headers"],
        "data": data["clean_data"]
    }
