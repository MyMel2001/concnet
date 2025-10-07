from flask import request, render_template_string
import requests
import re
from urllib.parse import urlparse
import time

DOMAIN = "concnet.test"

# ConcNet hosts file URL
HOSTS_URL = "https://raw.githubusercontent.com/ConcNet/hosts/refs/heads/main/hosts"

# Global variables
override_active = False
hosts_cache = {}
last_update = 0
CACHE_DURATION = 300  # 5 minutes cache

HTML_TEMPLATE = """
<!DOCTYPE html>
<html>
<head>
	<title>ConcNet Hosts</title>
</head>
<body>
	<center>{% if not override_active %}<br>{% endif %}
		<font size="7"><h4>ConcNet<br>Hosts</h4></font>
		<form method="post">
			{% if override_active %}
				<input type="submit" name="action" value="disable">
			{% else %}
				<input type="submit" name="action" value="enable">
			{% endif %}
		</form>
		<p>
			{% if override_active %}
				<b>ConcNet Hosts enabled!</b><br>
				Enter a URL in the address bar, or click <b>disable</b> to quit.
			{% else %}
				ConcNet Hosts disabled.<br>
				Click <b>enable</b> to begin.
			{% endif %}
		</p>
		<p>
			<small>Redirecting requests using online hosts file from:<br>
			{{ hosts_url }}</small>
		</p>
	</center>
</body>
</html>
"""

def get_override_status():
	global override_active
	return override_active

def fetch_hosts_file():
	"""Fetch and parse the ConcNet hosts file"""
	global hosts_cache, last_update
	
	current_time = time.time()
	if current_time - last_update < CACHE_DURATION:
		return hosts_cache
	
	try:
		response = requests.get(HOSTS_URL, timeout=10)
		if response.status_code == 200:
			hosts_cache = parse_hosts_content(response.text)
			last_update = current_time
			print(f"Updated hosts cache with {len(hosts_cache)} entries")
		else:
			print(f"Failed to fetch hosts file: {response.status_code}")
	except Exception as e:
		print(f"Error fetching hosts file: {str(e)}")
	
	return hosts_cache

def parse_hosts_content(content):
	"""Parse the hosts file content into a dictionary"""
	hosts_dict = {}
	
	for line in content.strip().split('\n'):
		line = line.strip()
		
		# Skip empty lines and comments
		if not line or line.startswith('#'):
			continue
			
		parts = line.split()
		if len(parts) >= 2:
			# First part is the target (IP or domain)
			target = parts[0]
			# All other parts are hostnames to redirect
			for hostname in parts[1:]:
				if hostname and not hostname.startswith('#'):
					hosts_dict[hostname] = target
	
	return hosts_dict

def resolve_hostname(hostname):
	"""Resolve a hostname using the ConcNet hosts file"""
	hosts = fetch_hosts_file()
	return hosts.get(hostname, None)

def handle_request(req):
	global override_active, hosts_cache

	parsed_url = urlparse(req.url)
	is_concnet_domain = parsed_url.netloc == DOMAIN

	if is_concnet_domain:
		if req.method == 'POST':
			action = req.form.get('action')
			if action == 'enable':
				override_active = True
			elif action == 'disable':
				override_active = False

		return render_template_string(HTML_TEMPLATE, 
								   override_active=override_active,
								   hosts_url=HOSTS_URL), 200

	# If extension is active, process the request
	if override_active:
		try:
			# Get the hostname from the request
			hostname = parsed_url.hostname
			
			# Check if this hostname should be redirected
			redirect_target = resolve_hostname(hostname)
			
			if redirect_target:
				# Handle both IP redirects and CNAME-like redirects
				if re.match(r'^\d+\.\d+\.\d+\.\d+$', redirect_target):
					# IP redirect - construct new URL with the IP
					new_url = req.url.replace(hostname, redirect_target)
					print(f"IP Redirect: {hostname} -> {redirect_target}")
				else:
					# CNAME-like redirect - redirect to the target domain
					new_url = req.url.replace(hostname, redirect_target)
					print(f"CNAME Redirect: {hostname} -> {redirect_target}")
				
				# Return redirect response
				return f"<html><head><meta http-equiv='refresh' content='0;url={new_url}'></head><body>Redirecting to {new_url}</body></html>", 200, {'Content-Type': 'text/html'}
			
			# If no redirect needed, let the request proceed normally
			print(f"No redirect for {hostname}")
			
		except Exception as e:
			print(f"Error in ConcNet processing: {str(e)}")
	
	# Return None to let the main proxy handle the request normally
	return None
