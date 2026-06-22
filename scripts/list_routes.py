from main import app

def list_routes():
    for route in app.routes:
        methods = getattr(route, 'methods', 'None')
        path = getattr(route, 'path', 'None')
        name = getattr(route, 'name', 'None')
        print(f"{methods} {path} [{name}]")

if __name__ == "__main__":
    list_routes()
