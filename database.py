import sqlite3

def conectar():
    # CAMBIAMOS A V5 PARA EMPEZAR CON UNA ARQUITECTURA LIMPIA MULTI-INQUILINO
    conexion = sqlite3.connect("torneos_1.db") 
    conexion.row_factory = sqlite3.Row 
    return conexion

def inicializar_bd():
    conexion = conectar()
    cursor = conexion.cursor()

    # --- 1. NUEVA TABLA MAESTRA DE CLIENTES (DUEÑOS DE LIGAS) ---
    conexion.execute('''CREATE TABLE IF NOT EXISTS usuarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre_liga TEXT,
            email TEXT UNIQUE,
            password TEXT,
            estado_pago TEXT DEFAULT 'Activo',
            fecha_vencimiento TEXT
        )
    ''')
    
    # --- 2. TABLAS MODIFICADAS (AHORA TIENEN DUEÑO: usuario_id) ---
    cursor.execute('''CREATE TABLE IF NOT EXISTS campos (
            id INTEGER PRIMARY KEY AUTOINCREMENT, 
            nombre TEXT NOT NULL,
            usuario_id INTEGER,
            FOREIGN KEY(usuario_id) REFERENCES usuarios(id))''')
    
    cursor.execute('''CREATE TABLE IF NOT EXISTS torneos (
            id INTEGER PRIMARY KEY AUTOINCREMENT, nombre TEXT NOT NULL, categoria TEXT,
            campo_id INTEGER, dias_juego TEXT, hora_inicio TEXT, hora_fin TEXT,
            duracion_partido INTEGER, duracion_meses REAL,
            usuario_id INTEGER,
            FOREIGN KEY(campo_id) REFERENCES campos(id),
            FOREIGN KEY(usuario_id) REFERENCES usuarios(id))''')

    # --- 3. LAS DEMÁS TABLAS SE QUEDAN IGUAL (Heredan la protección del Torneo) ---
    cursor.execute('''CREATE TABLE IF NOT EXISTS equipos (
            id INTEGER PRIMARY KEY AUTOINCREMENT, nombre TEXT NOT NULL, delegado TEXT,
            torneo_id INTEGER, FOREIGN KEY(torneo_id) REFERENCES torneos(id))''')

    cursor.execute('''CREATE TABLE IF NOT EXISTS partidos (
            id INTEGER PRIMARY KEY AUTOINCREMENT, torneo_id INTEGER, campo_id INTEGER, jornada INTEGER,  
            equipo_local_id INTEGER, equipo_visitante_id INTEGER, fecha TEXT, hora TEXT,
            goles_local INTEGER DEFAULT 0, goles_visitante INTEGER DEFAULT 0, estado TEXT DEFAULT 'Pendiente',
            FOREIGN KEY(torneo_id) REFERENCES torneos(id), FOREIGN KEY(campo_id) REFERENCES campos(id),
            FOREIGN KEY(equipo_local_id) REFERENCES equipos(id), FOREIGN KEY(equipo_visitante_id) REFERENCES equipos(id))''')

    cursor.execute('''CREATE TABLE IF NOT EXISTS jugadores (
            id INTEGER PRIMARY KEY AUTOINCREMENT, nombre TEXT NOT NULL, numero TEXT,
            equipo_id INTEGER, FOREIGN KEY(equipo_id) REFERENCES equipos(id))''')

    cursor.execute('''CREATE TABLE IF NOT EXISTS goles (
            id INTEGER PRIMARY KEY AUTOINCREMENT, partido_id INTEGER, jugador_id INTEGER, cantidad INTEGER DEFAULT 0,
            FOREIGN KEY(partido_id) REFERENCES partidos(id), FOREIGN KEY(jugador_id) REFERENCES jugadores(id))''')

    conexion.commit()
    conexion.close()