from pathlib import Path
import csv
import tkinter as tk
from tkinter import messagebox
from PIL import Image, ImageTk

# Project paths
BASE_DIR = Path(__file__).resolve().parent.parent

IMAGE_DIR = BASE_DIR / "models" / "label_review" / "pothole_test_review"

CSV_FILE = BASE_DIR / "models" / "label_review" / "pothole_manual_review.csv"

images = sorted([
    p for p in IMAGE_DIR.iterdir()
    if p.suffix.lower() in [".jpg", ".jpeg", ".png"]
])

if not images:
    raise FileNotFoundError("No review images found!")

# Load previous decisions, if available
decisions = {}

if CSV_FILE.exists():
    with open(CSV_FILE, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            decisions[row["image"]] = row["reviewed_label"]

index = 0
photo = None

# Window
root = tk.Tk()
root.title("CivicTrust AI - Pothole Image Review")
root.geometry("1000x750")

title = tk.Label(
    root,
    text="CivicTrust AI - Manual Pothole Review",
    font=("Arial", 20, "bold")
)
title.pack(pady=10)

image_label = tk.Label(root)
image_label.pack(pady=10)

filename_label = tk.Label(root, font=("Arial", 11))
filename_label.pack()

status_label = tk.Label(root, font=("Arial", 12, "bold"))
status_label.pack(pady=8)


def save_decisions():

    with open(CSV_FILE, "w", newline="", encoding="utf-8") as f:

        writer = csv.DictWriter(
            f,
            fieldnames=["image", "original_label", "reviewed_label"]
        )

        writer.writeheader()

        for path in images:
            writer.writerow({
                "image": path.name,
                "original_label": "pothole",
                "reviewed_label": decisions.get(path.name, "Not Reviewed")
            })


def show_image():

    global photo

    path = images[index]

    img = Image.open(path).convert("RGB")

    img.thumbnail((850, 500))

    photo = ImageTk.PhotoImage(img)

    image_label.config(image=photo)

    filename_label.config(
        text=f"{index + 1} / {len(images)}  |  {path.name}"
    )

    current = decisions.get(path.name, "Not Reviewed")

    status_label.config(
        text=f"Your review: {current}"
    )


def choose_label(label):

    decisions[images[index].name] = label

    save_decisions()

    next_image()


def next_image():

    global index

    if index < len(images) - 1:
        index += 1
        show_image()
    else:
        show_image()
        messagebox.showinfo(
            "Review complete",
            f"All images displayed!\n\nResults saved to:\n{CSV_FILE}"
        )


def previous_image():

    global index

    if index > 0:
        index -= 1
        show_image()


# Buttons
button_frame = tk.Frame(root)
button_frame.pack(pady=15)

tk.Button(
    button_frame,
    text="POTHOLE",
    width=18,
    height=2,
    bg="green",
    fg="white",
    command=lambda: choose_label("pothole")
).grid(row=0, column=0, padx=8)

tk.Button(
    button_frame,
    text="NO POTHOLE",
    width=18,
    height=2,
    bg="red",
    fg="white",
    command=lambda: choose_label("no pothole")
).grid(row=0, column=1, padx=8)

tk.Button(
    button_frame,
    text="NOT SURE",
    width=18,
    height=2,
    command=lambda: choose_label("not sure")
).grid(row=0, column=2, padx=8)

navigation = tk.Frame(root)
navigation.pack(pady=10)

tk.Button(
    navigation,
    text="Previous",
    width=15,
    command=previous_image
).grid(row=0, column=0, padx=10)

tk.Button(
    navigation,
    text="Next / Skip",
    width=15,
    command=next_image
).grid(row=0, column=1, padx=10)

show_image()

root.mainloop()