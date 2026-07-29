# MoviesFlix

MoviesFlix is a terminal-based interface that allows users to search for movies and TV shows and stream them directly through local media players (VLC, MPV, or FFplay) without opening a web browser or clicking through ad overlays.

## Screenshots

![Search Interface](screenshot_1.png)

![Playback Screen](screenshot_2.png)

## Requirements

- Python 3.8 or higher
- A supported media player (VLC is recommended. MPV and FFplay are also supported)

*Note: Python dependencies (requests, rich, pyfiglet, playwright) will automatically install on first run.*

## Setup and Usage

1. Clone or download the repository to your local machine.
2. Open your terminal and navigate to the project directory.
3. Run the tool using the provided batch script:
   ```cmd
   moviesflix
   ```
   *Alternatively, you can run `python moviesflix.py` directly.*
4. Search for your desired movie or TV show using keywords.
5. Select the title from the generated list to begin streaming directly in your media player.

## Disclaimer

This tool is created strictly for educational and research purposes. The author does not host, upload, or control any media streams. All content is parsed from third-party publicly available links. 

**API Dependency Notice:** This software relies on third-party backend APIs (like TMDB for metadata and various CDNs for streaming). The tool is provided as-is and may stop working at any time if these external APIs change their endpoints, update their anti-bot protections, or if the integrated API keys are revoked.
