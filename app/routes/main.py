from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user
from app.extensions import db
from app.models import Company, GovernmentJob, Notification, PrivateJob, Skill

main_bp = Blueprint("main", __name__)


@main_bp.route("/")
def home():
    stats = {
        "private_jobs": PrivateJob.query.filter_by(vacancy_status="Open").count(),
        "government_jobs": GovernmentJob.query.filter_by(recruitment_status="Open").count(),
        "companies": Company.query.filter_by(is_active=True).count(),
        "skills": Skill.query.filter_by(is_active=True).count(),
    }
    featured_private = PrivateJob.query.filter_by(vacancy_status="Open").order_by(PrivateJob.posted_date.desc()).limit(3).all()
    featured_gov = GovernmentJob.query.filter_by(recruitment_status="Open").order_by(GovernmentJob.application_last_date.asc()).limit(3).all()
    return render_template("main/home.html", stats=stats, featured_private=featured_private, featured_gov=featured_gov)


@main_bp.route("/about")
def about():
    return render_template("main/about.html")


@main_bp.route("/features")
def features():
    return render_template("main/features.html")


@main_bp.route("/contact", methods=["GET", "POST"])
def contact():
    if request.method == "POST":
        name = (request.form.get("name") or "").strip()
        email = (request.form.get("email") or "").strip()
        subject = (request.form.get("subject") or "").strip()
        message = (request.form.get("message") or "").strip()
        if not name or not email or not message:
            flash("Please fill in your name, email, and message.", "danger")
        else:
            notif = Notification(
                user_id=current_user.id if current_user.is_authenticated else None,
                title=f"Help Inquiry: {subject or 'General Support'}",
                message=f"From {name} ({email}): {message}",
                notification_type="System",
                is_global=False,
            )
            db.session.add(notif)
            db.session.commit()
            flash("Your inquiry has been recorded by the support desk.", "success")
            return redirect(url_for("main.contact"))
    return render_template("main/contact.html")
