#!/usr/bin/env python3
"""
Smart GitHub Statistics - processes repo by repo and accumulates totals
"""

import json
import urllib.request
import os
import time
from datetime import datetime, timedelta

# Load environment variables from .env file
def load_env():
    env_file = os.path.join(os.path.dirname(__file__), '.env')
    if os.path.exists(env_file):
        with open(env_file) as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith('#'):
                    key, value = line.split('=', 1)
                    os.environ[key] = value

load_env()

class SmartGitHubStats:
    def __init__(self, user: str = "smanders"):
        self.user = user
        self.base_url = "https://api.github.com"
        self.one_year_ago = (datetime.now() - timedelta(days=365)).isoformat() + "Z"
        self.request_delay = 1.0

    def make_request(self, url: str) -> Optional[Dict]:
        """Make authenticated request with rate limiting"""
        time.sleep(self.request_delay)

        token = os.environ.get('EXTERNPRO_XPRO_TOKEN')
        req = urllib.request.Request(url)
        req.add_header('User-Agent', 'GitHub-Stats-Script/1.0')
        req.add_header('Accept', 'application/vnd.github.v3+json')
        if token:
            req.add_header('Authorization', f'token {token}')

        try:
            with urllib.request.urlopen(req) as response:
                if response.status == 200:
                    return json.loads(response.read().decode('utf-8'))
                else:
                    print(f"HTTP {response.status} for {url}")
                    return None
        except Exception as e:
            print(f"Error fetching {url}: {e}")
            return None

    def process_repository(self, repo_name: str) -> Dict:
        """Process a single repository and return its statistics"""
        print(f"Processing {repo_name}...")

        # Skip wxTetris (not in externpro org)
        if repo_name == "wxTetris":
            return {'repo': repo_name, 'status': 'skipped', 'reason': 'Not in externpro organization'}

        # Determine if this is a user repo (only your commits) or external repo
        user_repos = ["externpro", "buildpro", "exdlpro"]
        is_user_repo = repo_name in user_repos

        # Get repository info
        repo_url = f"https://api.github.com/repos/externpro/{repo_name}"
        repo_data = self.make_request(repo_url)

        if not repo_data:
            return {'repo': repo_name, 'status': 'not_found'}

        # Get commits - different logic for user vs external repos
        if is_user_repo:
            # User repos: show total commits (all yours)
            commits = repo_data.get('size', 0)
        else:
            # External repos: count commits from your PRs only (all time, not just last year)
            commits = 0
            user_prs_url = f"https://api.github.com/search/issues?q=author:{self.user}+repo:externpro/{repo_name}+type:pr&per_page=100"
            user_prs_data = self.make_request(user_prs_url)
            if user_prs_data and 'items' in user_prs_data:
                for pr in user_prs_data['items'][:50]:  # Get more PRs for accurate commit count
                    pr_number = pr['number']
                    # Get actual commits from the PR commits endpoint
                    pr_commits_url = f"https://api.github.com/repos/externpro/{repo_name}/pulls/{pr_number}/commits"
                    pr_commits_data = self.make_request(pr_commits_url)
                    if pr_commits_data:
                        commits += len(pr_commits_data)

        # Get releases
        releases_url = f"https://api.github.com/repos/externpro/{repo_name}/releases?per_page=100"
        releases_data = self.make_request(releases_url)
        total_releases = len(releases_data) if releases_data else 0

        # Get user's releases in this repo (last year)
        user_releases = 0
        if releases_data:
            user_releases = len([r for r in releases_data
                              if r.get('author', {}).get('login') == self.user
                              and r.get('published_at', '') >= self.one_year_ago])

        # Get pull requests
        prs_url = f"https://api.github.com/repos/externpro/{repo_name}/pulls?state=all&per_page=100"
        prs_data = self.make_request(prs_url)
        total_prs = len(prs_data) if prs_data else 0

        # Get user's PRs in this repo (last year)
        user_prs_url = f"https://api.github.com/search/issues?q=author:{self.user}+repo:externpro/{repo_name}+type:pr+created:>={self.one_year_ago}"
        user_prs_data = self.make_request(user_prs_url)
        user_pr_count = user_prs_data.get('total_count', 0) if user_prs_data else 0

        return {
            'repo': repo_name,
            'commits': commits,
            'total_releases': total_releases,
            'user_releases': user_releases,
            'total_prs': total_prs,
            'user_prs': user_pr_count,
            'is_user_repo': is_user_repo,
            'status': 'success'
        }

    def process_repositories(self, repo_list: list) -> tuple:
        """Process all repositories and return results + totals"""
        results = []
        totals = {
            'commits': 0,
            'total_releases': 0,
            'user_releases': 0,
            'total_prs': 0,
            'user_prs': 0,
            'user_commits_in_prs': 0
        }

        for repo_name in repo_list:
            result = self.process_repository(repo_name)
            results.append(result)

            # Accumulate totals
            if result['status'] == 'success':
                totals['commits'] += result['commits']
                totals['total_releases'] += result['total_releases']
                totals['user_releases'] += result['user_releases']
                totals['total_prs'] += result['total_prs']
                totals['user_prs'] += result['user_prs']

        return results, totals

    def generate_report(self, results: list, totals: dict) -> str:
        """Generate markdown report"""
        report = f"""# externpro GitHub Statistics

## Repository Statistics

| Repository | Releases | Pull Requests | Commits |
|------------|----------|---------------|---------|
"""

        # Add each repository
        for result in results:
            if result['status'] == 'success':
                report += f"| {result['repo']} | {result['total_releases']} | {result['total_prs']} | {result['commits']:,} |\n"
            elif result.get('status') == 'skipped':
                report += f"| {result['repo']} | - | - | - |\n"
            else:
                report += f"| {result['repo']} | 0 | 0 | 0 |\n"

        # Add total row as part of table
        report += f"| **Total** | **{totals['total_releases']}** | **{totals['total_prs']}** | **{totals['commits']:,}** |\n"

        # Add metadata as bullet list
        successful_repos = [r for r in results if r['status'] == 'success']
        skipped_repos = [r for r in results if r.get('status') == 'skipped']
        report += f"""
## Information

- **Date Range**: {self.one_year_ago[:10]} to {datetime.now().strftime('%Y-%m-%d')}
- **Repositories Analyzed**: {len(successful_repos)}
- **Repositories Skipped**: {len(skipped_repos)} ({', '.join([r['repo'] for r in skipped_repos]) if skipped_repos else 'None'})
- **Report Generated**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
- **Note**: Commits for external repos show only your commits (from pull requests)
"""

        return report

def main():
    print("=== Smart GitHub Statistics Analysis ===")
    print("Processing repositories one by one...\n")

    stats = SmartGitHubStats()

    # Repository list from pros.cmake (handling duplicates - using last definition)
    repos = [
        "externpro", "buildpro", "exdlpro",  # Priority repos
        "activemq-cpp", "apr", "argon2", "azmq", "boost", "bzip2", "c-ares", "ceres-solver",
        "clang-format", "cppzmq", "curl", "eigen", "fecpp", "FFmpeg", "flatbuffers", "fmt",
        "geos", "geotranz", "glew", "googletest", "hdf5", "jasper", "jpegxp", "jxrlib",
        "libexpat", "libgeotiff", "libgit2", "libiconv", "librttopo", "libsodium", "libspatialite",
        "libssh2", "libstrophe", "libzmq", "lua", "LuaBridge", "nasm", "nlohmann_json",
        "node-addon-api", "nodeng", "nodexp", "nvJPEG2000", "OpenGL", "openh264", "openssl",
        "patch", "protobuf", "rapidjson", "rapidxml", "shapelib", "spatialite-tools", "spdlog",
        "SQLite3", "Threads", "wirehair", "wxWidgets", "wxInclude", "wxTetris", "wxx", "yasm",
        "zlib", "zmqpp"
    ]

    start_time = time.time()

    # Process repositories
    results, totals = stats.process_repositories(repos)

    # Generate report
    report = stats.generate_report(results, totals)

    # Save report
    with open('github_stats.md', 'w') as f:
        f.write(report)

    elapsed = time.time() - start_time
    print(f"\n✅ Completed in {elapsed:.1f} seconds")
    print(f"📊 Report saved to: github_stats.md")
    print(f"📈 Totals: {totals['commits']:,} commits, {totals['total_releases']} releases, {totals['user_prs']} user PRs")

if __name__ == "__main__":
    main()
