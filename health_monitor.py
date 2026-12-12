import mysql.connector
import os
from dotenv import load_dotenv
from decimal import Decimal
from datetime import datetime
import json
import sys
import math
import tempfile



def check_numbers(num):
    if isinstance(num, bool):
        return "string"
    if isinstance(num, int):
        return "int"
    if isinstance(num, (float, Decimal)):
        return "float" if math.isfinite(num) else "string"
    if isinstance(num, str):
        try:
            int(num)
            return "int"
        except ValueError:
            try:
                return "float" if math.isfinite(float(num)) else "string"
            except ValueError:
                return "string"
    return "string"


def close_database(mydb, cursor):
    """Attempt both closes independently; return any cleanup errors."""
    errors = []
    for name, resource in (("cursor", cursor), ("connection", mydb)):
        if resource is not None:
            try:
                resource.close()
            except Exception as err:
                errors.append(f"Failed to close {name}: {err}")
    return errors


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

    except Exception:
        for error in close_database(mydb, cursor):
            print(error, file=sys.stderr)
        raise

def get_mysql_server_info(cursor):
    vars = ('version', 'hostname', 'port', 'max_connections', )
    status = ('Uptime', 'Threads_connected','Threads_running', 'Max_used_connections', 'Aborted_connects', 'Connections', )
    placeholder_var = ", ".join(["%s"] * len(vars))
    placeholder_stat = ", ".join(["%s"] * len(status))
    sql_var = f"SHOW GLOBAL VARIABLES WHERE Variable_name IN ({placeholder_var})"
    sql_stat = f"SHOW GLOBAL STATUS WHERE Variable_name IN ({placeholder_stat})"
    info = {}
    cursor.execute(sql_var, vars)
    vars_result =cursor.fetchall()
    for res in vars_result:
        info.update({res[0].lower() : int(res[1]) if res[1].isdigit() else res[1]})

    cursor.execute(sql_stat, status)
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
    stat_query = ('Slow_queries', 'questions', )
    var_query = ('slow_query_log', 'long_query_time', 'slow_query_log_file', 'log_queries_not_using_indexes', 'log_output', )

    stat_placeholder = ", ".join(["%s"] * len(stat_query))
    var_placeholder = ", ".join(["%s"] * len(var_query))

    stat_sql = f"SHOW GLOBAL STATUS WHERE Variable_name IN ({stat_placeholder})"
    var_sql = f"SHOW GLOBAL VARIABLES WHERE Variable_name IN ({var_placeholder})"

    cursor.execute(stat_sql, stat_query)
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
    long_query_runs = []
    health_result = {}

    critical_count = 0
    warning_count = 0
    total_alerts = 0
    overall_status = None

    connections['category'] = 'connections'
    slow_query['category'] = 'slow_queries'
    threads['category'] = 'running_threads'
    connection_usage = None
    connections['value'] = None
    slow_query['value'] = slow_query_info['slow_query_percentage']
    threads['value'] = server_info['threads_running']

    if  (server_info['max_connections'] is not None and server_info['threads_connected'] is not None) and server_info['max_connections'] > 0 :
        connection_usage = (server_info['threads_connected'] / server_info['max_connections']) * 100

    if connection_usage is None:
        connections['severity'] = "UNKNOWN"
        connections['message'] = "UNKNOWN connection usage"
        connections['threshold'] = None
        overall_status = "UNKNOWN"
    else:
        if connection_usage >= 90:
            connections['severity'] = "CRITICAL"
            connections['message'] = "High connection usage"
            connections['threshold'] = 90
        elif connection_usage >= 70:
            connections['severity'] = "WARNING"
            connections['message'] = "Medium connection usage"
            connections['threshold'] = 70

        else:
            connections['severity'] = "HEALTHY"
            connections['message'] = "Low connection usage"
            connections['threshold'] = None

        connections['value'] = round(connection_usage, 2)


    if slow_query_info['slow_query_percentage'] is None:

        slow_query['severity'] = 'UNKNOWN'
        slow_query['message'] = 'UNKNOWN slow query percentage'
        slow_query['threshold'] = None
        overall_status = "UNKNOWN"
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
        overall_status = "UNKNOWN"
    else:
        if server_info['threads_running'] >= 25:
            threads['severity'] = "CRITICAL"
            threads['message'] = "High threads running"
            threads['threshold'] = 25
        elif server_info['threads_running'] >= 10:
            threads['severity'] = "WARNING"
            threads['message'] = "Medium threads running"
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

    for row in active_process:
        query_list = {
                        "category":"long_running_queries",
                        "process_id" : row['process_id'],
                        "database_name": row['database_name'],
                        "user": row['user'],
                        "value": row['time_seconds'],
                        "severity": "HEALTHY",
                        "message": "Low running query detected",
                        "threshold": None,
                        "query": row['query']
                        }
        if row['time_seconds'] is not None and row['command'] == "Query":
            if  row['time_seconds'] >= 30:
                query_list['severity'] = "CRITICAL" if row["time_seconds"] >= 60 else "WARNING"
                query_list['message'] = "Long running query detected" if  row["time_seconds"] >= 60 else "Medium running query detected"
                query_list['threshold'] = 60 if row["time_seconds"] >= 60 else 30

            if query_list["severity"] in ('CRITICAL', 'WARNING'):
                long_query_runs.append(query_list)

    alerts.extend(long_query_runs)

    if len(alerts) > 0:
        for alert in alerts:
            if alert['severity'] == "CRITICAL":
                critical_count += 1
            else:
                warning_count += 1

        total_alerts = len(alerts)

    if critical_count >= 1:
        overall_status = "CRITICAL"
    elif warning_count >= 1:
        overall_status = "WARNING"
    elif overall_status is None:
        overall_status = "HEALTHY"


    health_result["overall_status"] = overall_status
    health_result["total_alerts"] = total_alerts
    health_result["critical_count"] = critical_count
    health_result["warning_count"] = warning_count
    health_result["alerts"] = alerts



    return health_result




def create_report(server_info, database_size_info, largest_tables,
                  active_process, slow_query_info, health_check_result):
    temp_path = None
    try:
        now = datetime.now()
        date = now.strftime("%Y-%m-%d_%H-%M-%S-%f")
        date_time_str = now.strftime("%Y-%m-%d %H:%M:%S")
        reports_path = os.path.join(os.getcwd(), "reports")
        report_file_path = os.path.join(reports_path, f"database_report_{date}.json")
        report_data = {
            "title": "Database Health",
            "datetime": date_time_str,
            "server_info": server_info,
            "database_size_info": database_size_info,
            "largest_tables": largest_tables,
            "active_process": active_process,
            "slow_query_info": slow_query_info,
            "health_check": health_check_result,
        }
        # Serialize before opening any file, then publish the completed file atomically.
        content = json.dumps(report_data, indent=4, ensure_ascii=False, allow_nan=False)
        os.makedirs(reports_path, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=reports_path,
                                         suffix=".tmp", delete=False) as file:
            temp_path = file.name
            file.write(content)
        os.replace(temp_path, report_file_path)
        temp_path = None
        return {"success": True,
                "message": f"Report has been created successfully at {date_time_str}",
                "path": report_file_path}
    except Exception as err:
        result = {"success": False, "message": f"Error: {err}"}
        if temp_path is not None:
            try:
                os.remove(temp_path)
            except FileNotFoundError:
                pass
            except OSError as remove_err:
                result["cleanup_error"] = str(remove_err)
        return result


def main():
    mydb = None
    cursor = None
    exit_code = 0
    try:
        load_dotenv()
        mydb, cursor = sql_connection()
        server_info = get_mysql_server_info(cursor)
        database_size_info = get_database_size(cursor)
        largest_tables = get_largest_tables(cursor)
        active_process = get_active_processes(cursor)
        slow_query_info = get_slow_queries_info(cursor)
        health_check_result = health_check(server_info, slow_query_info, active_process)
        result = create_report(server_info, database_size_info, largest_tables,
                               active_process, slow_query_info, health_check_result)
        if result["success"]:
            print(result["message"])
            print(f"Report path: {result['path']}")
            print(f"Database status: {health_check_result['overall_status']}")
        else:
            print(result["message"], file=sys.stderr)
            if result.get("cleanup_error"):
                print(f"Cleanup error: {result['cleanup_error']}", file=sys.stderr)
            exit_code = 1
    except Exception as err:
        print(f"Health monitor failed ({type(err).__name__}): {err}", file=sys.stderr)
        exit_code = 1
    finally:
        cleanup_errors = close_database(mydb, cursor)
        for error in cleanup_errors:
            print(error, file=sys.stderr)
        if cleanup_errors:
            exit_code = 1
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
