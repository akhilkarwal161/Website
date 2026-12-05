# persinfo/views.py
import json
import os
import logging
import requests
from django.shortcuts import render, Http404
from django.conf import settings
from django.urls import NoReverseMatch, reverse
from django.views.decorators.http import require_safe
from django_ratelimit.decorators import ratelimit
from .forms import ContactForm

logger = logging.getLogger(__name__)
CANONICAL_ORIGIN = 'https://akhilkarwal.com'

def send_slack_notification(name, email, subject, message):
    """Sends a Slack notification via Slack Webhook."""
    webhook_url = os.getenv('SLACK_WEBHOOK_URL')

    if not webhook_url:
        logger.warning("Slack notification skipped: Missing SLACK_WEBHOOK_URL environment variable.")
        return

    slack_text = (
        f"*New Contact Form Submission*\n\n"
        f"*Name:* {name}\n"
        f"*Email:* {email}\n"
        f"*Subject:* {subject or 'No Subject'}\n\n"
        f"*Message:*\n{message}"
    )

    payload = {
        "text": slack_text
    }
    
    try:
        response = requests.post(webhook_url, json=payload, timeout=15)
        response.raise_for_status()
        logger.info("Slack notification sent successfully.")
    except Exception as e:
        logger.error("Failed to send Slack notification: %s", e)

def load_portfolio_data():
    """Reads projects and skills data dynamically from JSON file inside repository to avoid idle DB hosting costs."""
    json_path = os.path.join(settings.BASE_DIR, 'persinfo', 'portfolio_data.json')
    try:
        with open(json_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:
        logger.error("Failed to load portfolio JSON: %s", e)
        return {'projects': [], 'skills': []}

def get_client_ip(group, request):
    """Accurately extracts client IP behind proxies/load balancers (e.g. Cloud Run X-Forwarded-For) with local fallback."""
    x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
    if x_forwarded_for:
        return x_forwarded_for.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR', '127.0.0.1')

@ratelimit(key=get_client_ip, rate='40/m', block=True)
def home_view(request):
    data = load_portfolio_data()
    projects = data.get('projects', [])[:3]
    skills = sorted(data.get('skills', []), key=lambda x: x.get('name', '').lower())

    context = {
        'projects': projects,
        'skills': skills,
        'page_title': 'Home - Akhil Karwal Portfolio'
    }
    return render(request, 'persinfo/home.html', context)

@ratelimit(key=get_client_ip, rate='40/m', block=True)
def projects_view(request):
    data = load_portfolio_data()
    all_projects = data.get('projects', [])
    context = {
        'all_projects': all_projects,
        'page_title': 'My Projects - Akhil Karwal Portfolio'
    }
    return render(request, 'persinfo/projects.html', context)

@ratelimit(key=get_client_ip, rate='30/m', block=True)
@ratelimit(key=get_client_ip, rate='5/m', method='POST', block=True)
def contact_view(request):
    page_title = 'Contact - Akhil Karwal Portfolio'
    if request.method != 'POST':
        return render(request, 'persinfo/contact.html', {'page_title': page_title})

    success_context = {
        'success_message': 'Your message has been sent successfully!',
        'page_title': page_title,
    }
    form = ContactForm(request.POST)
    if form.is_valid():
        message_obj = form.save()
        send_slack_notification(
            message_obj.name,
            message_obj.email,
            message_obj.subject,
            message_obj.message,
        )
        # Print to stdout so Cloud Run captures submissions in Cloud Logging without extra logging config.
        print("\n[CONTACT_MESSAGE] Received submission:")
        print(f"Name: {message_obj.name}")
        print(f"Email: {message_obj.email}")
        print(f"Subject: {message_obj.subject}")
        print(f"Message: {message_obj.message}\n")
        return render(request, 'persinfo/contact.html', success_context)

    # Return fake success to bots that trip spam/honeypot checks so they stop probing fields.
    errors_flat = [error for error_list in form.errors.values() for error in error_list]
    if "Spam detected." in errors_flat:
        return render(request, 'persinfo/contact.html', success_context)

    return render(request, 'persinfo/contact.html', {
        'error_message': 'Please fill in all required fields correctly.',
        'page_title': page_title,
    })

@ratelimit(key=get_client_ip, rate='40/m', block=True)
def project_detail(request, project_id):
    data = load_portfolio_data()
    projects = data.get('projects', [])

    project_idx, project = next(
        ((idx, p) for idx, p in enumerate(projects) if int(p.get('id', 0)) == int(project_id)),
        (-1, None),
    )
    if not project:
        raise Http404("Project not found")

    prev_project = projects[project_idx - 1] if project_idx > 0 else None
    next_project = projects[project_idx + 1] if project_idx < len(projects) - 1 else None

    context = {
        'project': project,
        'prev_project': prev_project,
        'next_project': next_project,
        'page_title': f"{project.get('title')} - Project Details"
    }
    return render(request, 'persinfo/project.html', context)


@require_safe
def sitemap_view(request):
    urls = [
        {'loc': f"{CANONICAL_ORIGIN}{reverse('persinfo:home')}", 'changefreq': 'weekly', 'priority': '1.0'},
        {'loc': f"{CANONICAL_ORIGIN}{reverse('persinfo:projects')}", 'changefreq': 'weekly', 'priority': '0.8'},
        {'loc': f"{CANONICAL_ORIGIN}{reverse('persinfo:contact')}", 'changefreq': 'weekly', 'priority': '0.8'},
    ]

    seen_project_ids = set()
    for project in load_portfolio_data().get('projects', []):
        raw_id = project.get('id') if isinstance(project, dict) else None
        if isinstance(raw_id, bool):
            continue
        try:
            project_id = int(raw_id)
            project_path = reverse('persinfo:project_detail', args=[project_id])
        except (TypeError, ValueError, NoReverseMatch):
            continue
        if project_id in seen_project_ids:
            continue
        seen_project_ids.add(project_id)
        urls.append({
            'loc': f"{CANONICAL_ORIGIN}{project_path}",
            'changefreq': 'monthly',
            'priority': '0.7',
        })

    return render(request, 'sitemap.xml', {'urls': urls}, content_type='application/xml')
