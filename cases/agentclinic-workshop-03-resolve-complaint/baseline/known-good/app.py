import uvicorn
from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from models import Complaint, complaints

app = FastAPI()
templates = Jinja2Templates(directory="templates")


@app.get("/")
def home(request: Request):
    return templates.TemplateResponse(request, "home.html")


@app.get("/complaints")
def complaints_board(request: Request):
    return templates.TemplateResponse(
        request, "complaints.html", {"complaints": complaints}
    )


@app.post("/complaints")
def add_complaint(agent_name: str = Form(...), text: str = Form(...)):
    complaints.append(Complaint(agent_name, text))
    return RedirectResponse("/complaints", status_code=303)


@app.post("/complaints/{complaint_id}/resolve")
def resolve_complaint(complaint_id: int):
    for complaint in complaints:
        if complaint.id == complaint_id:
            complaint.status = "closed"
            return RedirectResponse("/complaints", status_code=303)
    raise HTTPException(status_code=404, detail="Complaint not found")


if __name__ == "__main__":
    uvicorn.run("app:app", reload=True)
