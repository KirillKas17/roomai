import os


def init_project():
    print("Initializing RoomAI project structure...")
    dirs = ['data', 'logs', 'models', '.cache', 'data/projects', 'data/assets']
    for d in dirs:
        os.makedirs(d, exist_ok=True)
        print(f"Created directory: {d}")
    
    # Create empty db if not exists (handled by sqlalchemy usually, but good for script)
    print("Project initialization complete.")

if __name__ == "__main__":
    init_project()
