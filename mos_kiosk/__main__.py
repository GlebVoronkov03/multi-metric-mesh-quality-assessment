"""python -m mos_kiosk"""
import uvicorn


def main() -> None:
    uvicorn.run("mos_kiosk.server:app", host="127.0.0.1", port=8765, reload=False)


if __name__ == "__main__":
    main()
