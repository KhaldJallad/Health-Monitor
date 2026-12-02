import mysql.connector
import os
from dotenv import load_dotenv
from decimal import Decimal
load_dotenv()


def check_numbers(num):
    try:
        int(num)
        return "int"
    except(ValueError, TypeError):
        try:
            float(num)
            return "float"
        except (ValueError, TypeError):
            return "string"

def sql_connection():
    mydb = None
    cursor = None 
    try:
        mydb = mysql.connector.connect(
            host = os.getenv("DB_HOST"),
            port = os.getenv("DB_PORT"),
            user = os.getenv("DB_USER"),
            password = os.getenv("DB_PASS"),
            database = os.getenv("DB_NAME")
        )

        if not mydb.is_connected():
            raise Exception ("Database not connected")
        
        cursor = mydb.cursor()

        return mydb, cursor
    
    except Exception as err:
        if cursor is not None:
            cursor.close()

        if mydb is not None:
            mydb.close()
        raise

def get_mysql_server_info(cursor):
    vars = ('version', 'hostname', 'port', 'max_connections', )
    status = ('Uptime', 'Threads_connected','Threads_running', 'Max_used_connections', 'Aborted_connects', 'Connections', )
    placeholder_var = ", ".join(["%s"] * len(vars))
    placeholder_stat = ", ".join(["%s"] * len(status))
    sqlVar = f"SHOW GLOBAL VARIABLES WHERE Variable_name IN ({placeholder_var})"
    sqlStat = f"SHOW GLOBAL STATUS WHERE Variable_name IN ({placeholder_stat})"
    info = {}
    cursor.execute(sqlVar, vars)
    vars_result =cursor.fetchall()
    for res in vars_result:
        info.update({res[0].lower() : int(res[1]) if res[1].isdigit() else res[1]})
        
    cursor.execute(sqlStat, status)
    stat_result = cursor.fetchall()
    for res in stat_result:  
        info.update({res[0].lower() : int(res[1]) if res[1].isdigit() else res[1]})

    return info

def get_database_size(cursor):
    infos = []
    sql = """   SELECT 
                TABLE_SCHEMA AS database_name,
                COUNT(TABLE_NAME) AS total_tables , 
                ROUND(SUM(TABLE_ROWS), 2) AS estimated_total_rows,
                ROUND((SUM(DATA_LENGTH) / (1024 * 1024)), 2) AS data_size_mb,
                ROUND((SUM(INDEX_LENGTH) / (1024 * 1024)), 2) AS index_size_mb,
                ROUND((SUM(DATA_LENGTH) + SUM(INDEX_LENGTH)) / (1024 * 1024),2) AS total_size_mb
                FROM information_schema.TABLES 
                WHERE  TABLE_TYPE = 'BASE TABLE'
                AND TABLE_SCHEMA NOT IN ('information_schema', 'performance_schema', 'mysql', 'sys')
                GROUP BY (TABLE_SCHEMA)
                ORDER BY total_size_mb DESC
                """
    cursor.execute(sql)
    columns = cursor.column_names
    rows = cursor.fetchall()
    for row in rows:
        infos.append(dict(zip(columns, row)))


    for info in infos:
        for key, val in info.items():
            if isinstance(val, Decimal):
                info[key] = float(val)
            else:
                info[key] = val            

    return infos 
    
def get_largest_tables(cursor):
    info = []

    sql = """ SELECT 
              TABLE_SCHEMA AS database_name,
              TABLE_NAME AS table_name,
              ENGINE,
              TABLE_ROWS AS estimated_rows,
              ROUND(DATA_LENGTH / (1024 * 1024) , 2) AS data_size_mb,
              ROUND(INDEX_LENGTH / (1024 * 1024), 2) AS index_size_mb,
              ROUND((DATA_LENGTH + INDEX_LENGTH) / (1024 * 1024), 2) AS total_size_mb
              FROM information_schema.TABLES
              WHERE TABLE_SCHEMA NOT IN ('information_schema', 'mysql', 'performance_schema', 'sys')
              AND TABLE_TYPE = 'BASE TABLE'
              ORDER BY total_size_mb DESC 
              LIMIT 10
              """
    cursor.execute(sql)
    columns = cursor.column_names
    rows = cursor.fetchall()
    for row in rows:
        info.append(dict(zip(columns, row)))

    for rows in info:
        for key, val in rows.items():
            if isinstance(val, Decimal):
                rows[key] = float(val)
            else:
                rows[key] = val
    
    return info

def get_active_processes(cursor):
    
    info = []
    sql = """   SELECT 
                ID AS 'process_id',
                USER AS 'user',
                HOST AS 'host',
                DB AS 'database_name',
                COMMAND AS 'command',
                TIME AS 'time_seconds',
                STATE AS 'state',
                INFO AS 'query'
                FROM  information_schema.PROCESSLIST 
                WHERE COMMAND NOT LIKE'%Sleep%'
                ORDER BY TIME DESC
                """
    
    cursor.execute(sql)
    columns = cursor.column_names
    rows = cursor.fetchall()

    for row in rows:
        info.append(dict(zip(columns, row)))
    
    return info


def get_slow_queries_info(cursor):
    info = {}
    stat_quiery = ('Slow_queries', 'questions', )
    var_query = ('slow_query_log', 'long_query_time', 'slow_query_log_file', 'log_queries_not_using_indexes', 'log_output', )

    stat_placeholder = ", ".join(["%s"] * len(stat_quiery))
    var_placeholdr = ", ".join(["%s"] * len(var_query))

    stat_sql = f"SHOW GLOBAL STATUS WHERE Variable_name IN ({stat_placeholder})"
    var_sql = f"SHOW GLOBAL VARIABLES WHERE Variable_name IN ({var_placeholdr})"

    cursor.execute(stat_sql, stat_quiery)
    status_rows = cursor.fetchall()
    
    for row in status_rows:
        if check_numbers(row[1]) == "int":
            info.update({row[0].lower() : int(row[1])})
        elif check_numbers(row[1]) == "float":
            info.update({row[0].lower() : float(row[1])})
        else:
            info.update({row[0].lower() : row[1]})


    cursor.execute(var_sql, var_query)
    var_rows = cursor.fetchall()
    for row in var_rows:
        if check_numbers(row[1]) == "int":
            info.update({row[0].lower() : int(row[1])})
        elif check_numbers(row[1]) == "float":
            info.update({row[0].lower() : float(row[1])})
        else:
            info.update({row[0].lower() : row[1]})

    info['slow_query_percentage'] = None

    if info['questions'] != 0:
        info['slow_query_percentage'] = round((info['slow_queries'] / info['questions']) * 100, 2)

    return info
    
    
def health_check(server_info, slow_query_info, active_process):
    alerts = []
    connections = {}
    slow_query = {}
    threads = {}
    connections['category'] = 'connections'
    slow_query['category'] = 'slow_queries'
    threads['category'] = 'running_threads'
    connectoin_usage = None
    connections['value'] = None
    slow_query['value'] = slow_query_info['slow_query_percentage']
    threads['value'] = server_info['threads_running']

    if server_info['max_connections'] != 0:
        connectoin_usage = (server_info['threads_connected'] / server_info['max_connections']) * 100

    if connectoin_usage is None:
        connections['severity'] = "UNKNOWN"
        connections['message'] = "UNKNOWN connection usage"
        connections['threshold'] = None
    else:
        if connectoin_usage >= 90:
            connections['severity'] = "CRITICAL"
            connections['message'] = "High connection usage"
            connections['threshold'] = 90
        elif connectoin_usage >= 70:
            connections['severity'] = "WARNING"
            connections['message'] = "Meduim connection usage"
            connections['threshold'] = 70
            
        else:
            connections['severity'] = "HEALTHY"
            connections['message'] = "Low connection usage"
            connections['threshold'] = None
        
        connections['value'] = round(connectoin_usage, 2)
    
 
    if slow_query_info['slow_query_percentage'] is None:
        
        slow_query['severity'] = 'UNKNOWN'
        slow_query['message'] = 'UNKNOWN slow query percentage'
        slow_query['threshold'] = None
    else:
        if slow_query_info['slow_query_percentage'] >= 10:
            slow_query['severity'] = 'CRITICAL'
            slow_query['message'] = 'High slow query percentage'
            slow_query['threshold'] = 10
        elif slow_query_info['slow_query_percentage'] >= 5:
            slow_query['severity'] = 'WARNING'
            slow_query['message'] = 'Medium slow query percentage'
            slow_query['threshold'] = 5
        else: 
            slow_query['severity'] = 'HEALTHY'
            slow_query['message'] = 'Low slow query percentage'
            slow_query['threshold'] = None

    if threads['value'] is None:
        threads['severity'] = 'UNKNOWN'
        threads['message'] = 'UNKNOWN threads running'
        threads['threshold'] = None
    else:
        if server_info['threads_running'] >= 25:
            threads['severity'] = "CRITICAL"
            threads['message'] = "High threads running"
            threads['threshold'] = 25
        elif server_info['threads_running'] >= 10:
            threads['severity'] = "WARNING"
            threads['message'] = "Meduim threads running"
            threads['threshold'] = 10
            
        else:
            threads['severity'] = "HEALTHY"
            threads['message'] = "Low threads running"
            threads['threshold'] = None
        

    if connections['severity'] in ("CRITICAL", "WARNING"):
        alerts.append(connections)
    if slow_query['severity'] in ("CRITICAL", "WARNING"):
        alerts.append(slow_query)
    if threads['severity'] in ("CRITICAL", "WARNING"):
        alerts.append(threads)
    


try:
    mydb = None
    cursor = None
    
    mydb, cursor = sql_connection()
    server_info = get_mysql_server_info(cursor)
    database_size_info = get_database_size(cursor)
    largest_tables = get_largest_tables(cursor)
    active_process = get_active_processes(cursor)
    slow_query_info = get_slow_queries_info(cursor)
    helth_check = health_check(server_info, slow_query_info, active_process)
except Exception as err:
    print(err)

finally:
    if cursor is not None:
        cursor.close()

    if mydb is not None:
        mydb.close()

