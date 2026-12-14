from django.db import models


class StudentUser(models.Model):
    user_id = models.AutoField(primary_key=True)
    email = models.CharField(max_length=255, unique=True)
    password_hash = models.TextField()
    role = models.CharField(max_length=32, default="Student")
    is_active = models.IntegerField(default=1)
    is_verified = models.IntegerField(default=0)

    class Meta:
        db_table = "users"

    def __str__(self):
        return self.email


class StudentProfile(models.Model):
    student_id = models.IntegerField(primary_key=True)
    roll_number = models.CharField(max_length=64, blank=True, default="")
    first_name = models.CharField(max_length=150, blank=True, default="")
    last_name = models.CharField(max_length=150, blank=True, default="")
    department = models.CharField(max_length=150, blank=True, default="")
    graduation_year = models.IntegerField(default=2027, null=True, blank=True)
    cgpa = models.FloatField(default=0.0, null=True, blank=True)
    preferred_opportunity_type = models.CharField(max_length=32, default="Both", blank=True)
    verification_status = models.CharField(max_length=32, default="Pending", blank=True)
    active_resume_id = models.CharField(max_length=128, null=True, blank=True)
    placement_readiness_score = models.FloatField(default=0.0, null=True, blank=True)
    phone_number = models.CharField(max_length=50, blank=True, default="", null=True)
    linkedin = models.CharField(max_length=255, blank=True, default="", null=True)
    github = models.CharField(max_length=255, blank=True, default="", null=True)
    bio = models.TextField(blank=True, default="", null=True)
    admission_year = models.IntegerField(null=True, blank=True)
    passout_year = models.IntegerField(null=True, blank=True)
    program = models.CharField(max_length=100, blank=True, default="", null=True)

    class Meta:
        db_table = "student_profiles"

    def __str__(self):
        return f"{self.first_name} {self.last_name}".strip() or f"Student {self.student_id}"


class LegacyProfile(models.Model):
    student_id = models.CharField(max_length=64, primary_key=True)
    name = models.CharField(max_length=150, blank=True, default="", null=True)
    email = models.CharField(max_length=255, unique=True, null=True, blank=True)
    roll_no = models.CharField(max_length=64, blank=True, default="", null=True)
    dept = models.CharField(max_length=150, blank=True, default="", null=True)
    year = models.CharField(max_length=50, blank=True, default="", null=True)
    cgpa = models.CharField(max_length=20, blank=True, default="", null=True)
    contact = models.CharField(max_length=50, blank=True, default="", null=True)
    linkedin = models.CharField(max_length=255, blank=True, default="", null=True)
    github = models.CharField(max_length=255, blank=True, default="", null=True)
    bio = models.TextField(blank=True, default="", null=True)
    profile_completion_pct = models.IntegerField(default=0, null=True, blank=True)
    verified_by_faculty = models.IntegerField(default=0, null=True, blank=True)
    consent_resume_sharing = models.IntegerField(default=1, null=True, blank=True)
    admission_year = models.CharField(max_length=50, blank=True, default="", null=True)
    passout_year = models.CharField(max_length=50, blank=True, default="", null=True)
    program = models.CharField(max_length=100, blank=True, default="", null=True)

    class Meta:
        db_table = "profile"


class Resume(models.Model):
    resume_id = models.CharField(max_length=128, primary_key=True)
    filename = models.CharField(max_length=255, blank=True, default="")
    file_size = models.CharField(max_length=50, blank=True, default="")
    upload_date = models.CharField(max_length=100, blank=True, default="")
    version = models.IntegerField(default=1)
    status = models.CharField(max_length=50, default="Parsed")
    parsed_data = models.TextField(blank=True, default="{}", null=True)
    file_url = models.CharField(max_length=1000, blank=True, default="", null=True)

    class Meta:
        db_table = "resume"


class Skill(models.Model):
    skill_id = models.CharField(max_length=128, primary_key=True)
    skill_name = models.CharField(max_length=150)
    category = models.CharField(max_length=100, default="Manual Tag", blank=True)
    source = models.CharField(max_length=50, default="manual", blank=True)
    student_id = models.IntegerField(null=True, blank=True, db_index=True)

    class Meta:
        db_table = "skills"


class Application(models.Model):
    application_id = models.CharField(max_length=128, primary_key=True)
    student_id = models.CharField(max_length=64, blank=True, default="", null=True, db_index=True)
    student_name = models.CharField(max_length=200, blank=True, default="", null=True)
    student_email = models.CharField(max_length=255, blank=True, default="", null=True, db_index=True)
    opportunity_id = models.CharField(max_length=128, blank=True, default="", null=True, db_index=True)
    opportunity_title = models.CharField(max_length=255, blank=True, default="", null=True)
    organization = models.CharField(max_length=255, blank=True, default="", null=True)
    applied_date = models.CharField(max_length=50, blank=True, default="", null=True)
    status = models.CharField(max_length=64, default="Applied", blank=True)
    last_updated = models.CharField(max_length=100, blank=True, default="", null=True)
    notes = models.TextField(blank=True, default="", null=True)

    class Meta:
        db_table = "applications"


class Notification(models.Model):
    id = models.CharField(max_length=128, primary_key=True)
    student_email = models.CharField(max_length=255, blank=True, default="", null=True, db_index=True)
    title = models.CharField(max_length=200, blank=True, default="")
    message = models.TextField(blank=True, default="")
    timestamp = models.CharField(max_length=64, blank=True, default="")
    read = models.IntegerField(default=0)
    type = models.CharField(max_length=64, default="info", blank=True)

    class Meta:
        db_table = "notifications"
