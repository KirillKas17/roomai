import os
import shutil


def reset_data():
    confirm = input("Are you sure you want to reset all data? (y/N): ")
    if confirm.lower() == 'y':
        dirs = ['data', 'logs', 'models', '.cache']
        for d in dirs:
            if os.path.exists(d):
                shutil.rmtree(d)
                os.makedirs(d)
                print(f"Reset directory: {d}")
        if os.path.exists("roomai.db"):
            os.remove("roomai.db")
            print("Removed database.")
        print("Data reset complete.")
    else:
        print("Aborted.")

if __name__ == "__main__":
    reset_data()
