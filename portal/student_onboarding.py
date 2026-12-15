import secrets
import time

from django import forms
from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.password_validation import validate_password
from django.core.mail import send_mail
from django.db import transaction
from django.shortcuts import redirect, render

from .models import Student


OTP_LIFETIME = 600
OTP_COOLDOWN = 60
OTP_MAX_ATTEMPTS = 5
SESSION_KEY = "careerbridge_student_claim"


class StudentAccountRequestForm(forms.Form):
    roll_no = forms.CharField(
        max_length=20,
        label="University roll number",
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "e.g. BCSF25M545",
        }),
    )
    email = forms.EmailField(
        label="University email",
        widget=forms.EmailInput(attrs={
            "class": "form-control",
            "placeholder": "Your university email",
        }),
    )

    def clean_roll_no(self):
        return self.cleaned_data["roll_no"].strip()

    def clean_email(self):
        return self.cleaned_data["email"].strip().lower()


class StudentAccountVerifyForm(forms.Form):
    otp = forms.CharField(
        max_length=6,
        min_length=6,
        label="Six-digit verification code",
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "000000",
            "inputmode": "numeric",
            "autocomplete": "one-time-code",
        }),
    )
    password1 = forms.CharField(
        label="Create password",
        widget=forms.PasswordInput(attrs={
            "class": "form-control",
            "autocomplete": "new-password",
        }),
    )
    password2 = forms.CharField(
        label="Confirm password",
        widget=forms.PasswordInput(attrs={
            "class": "form-control",
            "autocomplete": "new-password",
        }),
    )

    def clean_password1(self):
        password = self.cleaned_data["password1"]
        validate_password(password)
        return password

    def clean(self):
        cleaned = super().clean()
        if (
            cleaned.get("password1")
            and cleaned.get("password2")
            and cleaned["password1"] != cleaned["password2"]
        ):
            self.add_error("password2", "Passwords do not match.")
        return cleaned


def student_account_claim(request):
    if request.user.is_authenticated:
        return redirect("home")

    User = get_user_model()
    pending = request.session.get(SESSION_KEY)

    if request.method == "POST":
        action = request.POST.get("action", "send")

        if action == "verify":
            if not pending:
                messages.error(request, "Request a new verification code.")
                return redirect("student_account_claim")

            if time.time() > pending["expires_at"]:
                request.session.pop(SESSION_KEY, None)
                messages.error(request, "The code expired. Request another code.")
                return redirect("student_account_claim")

            form = StudentAccountVerifyForm(request.POST)

            if form.is_valid():
                pending["attempts"] += 1
                request.session[SESSION_KEY] = pending

                if pending["attempts"] > OTP_MAX_ATTEMPTS:
                    request.session.pop(SESSION_KEY, None)
                    messages.error(request, "Too many attempts. Request a new code.")
                    return redirect("student_account_claim")

                if not check_password(form.cleaned_data["otp"], pending["otp_hash"]):
                    messages.error(request, "Invalid verification code.")
                    return render(request, "portal/student_account_claim.html", {
                        "verify_form": form,
                        "pending": True,
                    })

                try:
                    with transaction.atomic():
                        try:
                            student = Student.objects.select_for_update().get(
                                roll_no__iexact=pending["roll_no"],
                                email__iexact=pending["email"],
                            )
                        except Student.DoesNotExist:
                            raise ValueError("Student record unavailable.")


                        existing_user = student.user

                        # Only an existing administrator link may be transferred.
                        # A profile linked to another ordinary account is protected.
                        if existing_user and not existing_user.is_superuser:
                            raise ValueError("Student account unavailable.")

                        username = student.roll_no
                        username_matches = User.objects.filter(
                            username__iexact=username
                        )
                        email_matches = User.objects.filter(
                            email__iexact=student.email
                        )

                        if existing_user:
                            username_matches = username_matches.exclude(
                                pk=existing_user.pk
                            )
                            email_matches = email_matches.exclude(
                                pk=existing_user.pk
                            )

                        if username_matches.exists() or email_matches.exists():
                            raise ValueError("Account details unavailable.")

                        new_user = User.objects.create_user(
                            username=username,
                            email=student.email,
                            password=form.cleaned_data["password1"],
                        )

                        student.user = new_user
                        student.save(update_fields=["user"])

                except ValueError:
                    request.session.pop(SESSION_KEY, None)
                    messages.error(
                        request,
                        "We could not complete account activation. Contact your department.",
                    )
                    return redirect("student_account_claim")

                request.session.pop(SESSION_KEY, None)
                login(
                    request,
                    new_user,
                    backend="django.contrib.auth.backends.ModelBackend",
                )
                messages.success(request, "Your student account is ready.")
                return redirect("student_dashboard")

            return render(request, "portal/student_account_claim.html", {
                "verify_form": form,
                "pending": True,
            })

        if action == "resend":
            if not pending:
                return redirect("student_account_claim")

            if time.time() - pending["last_sent"] < OTP_COOLDOWN:
                messages.warning(request, "Please wait before requesting another code.")
                return render(request, "portal/student_account_claim.html", {
                    "verify_form": StudentAccountVerifyForm(),
                    "pending": True,
                })

            roll_no = pending["roll_no"]
            email = pending["email"]

        else:
            form = StudentAccountRequestForm(request.POST)
            if not form.is_valid():
                return render(request, "portal/student_account_claim.html", {
                    "request_form": form,
                })

            roll_no = form.cleaned_data["roll_no"]
            email = form.cleaned_data["email"]

            if pending and time.time() - pending["last_sent"] < OTP_COOLDOWN:
                messages.warning(request, "Please wait before requesting another code.")
                return render(request, "portal/student_account_claim.html", {
                    "verify_form": StudentAccountVerifyForm(),
                    "pending": True,
                })

        student = Student.objects.filter(
            roll_no__iexact=roll_no,
            email__iexact=email,
        ).first()

        allowed = bool(student)
        if student and student.user_id:
            allowed = student.user.is_superuser

        if student and allowed:
            username_matches = User.objects.filter(
                username__iexact=student.roll_no
            )
            email_matches = User.objects.filter(
                email__iexact=student.email
            )

            if student.user_id:
                username_matches = username_matches.exclude(pk=student.user_id)
                email_matches = email_matches.exclude(pk=student.user_id)

            if username_matches.exists() or email_matches.exists():
                allowed = False

        # Do not reveal whether a roll number/email matches a student record.
        if allowed:
            otp = f"{secrets.randbelow(1_000_000):06d}"
            try:
                send_mail(
                    "CareerBridge student account verification",
                    (
                        f"Your CareerBridge verification code is {otp}.\n\n"
                        "It expires in 10 minutes. If you did not request this, "
                        "you can ignore this email."
                    ),
                    None,
                    [email],
                    fail_silently=False,
                )
            except Exception:
                messages.error(
                    request,
                    "We could not send the verification email. Please try again later.",
                )
                return render(request, "portal/student_account_claim.html", {
                    "request_form": StudentAccountRequestForm(),
                })

            request.session[SESSION_KEY] = {
                "roll_no": roll_no,
                "email": email,
                "otp_hash": make_password(otp),
                "expires_at": time.time() + OTP_LIFETIME,
                "last_sent": time.time(),
                "attempts": 0,
            }

        else:
            # Keep the response generic for unknown or unavailable records.
            messages.info(
                request,
                "If the details match an eligible student record, a verification email will be sent.",
            )
            return render(request, "portal/student_account_claim.html", {
                "request_form": StudentAccountRequestForm(),
            })

        messages.success(request, "A verification code has been sent to your university email.")
        return render(request, "portal/student_account_claim.html", {
            "verify_form": StudentAccountVerifyForm(),
            "pending": True,
        })

    if pending and time.time() > pending["expires_at"]:
        request.session.pop(SESSION_KEY, None)
        pending = None

    if pending:
        return render(request, "portal/student_account_claim.html", {
            "verify_form": StudentAccountVerifyForm(),
            "pending": True,
        })

    return render(request, "portal/student_account_claim.html", {
        "request_form": StudentAccountRequestForm(),
    })
