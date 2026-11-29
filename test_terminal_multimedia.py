import importlib.util
import pathlib
import tempfile
import unittest


MODULE_PATH = pathlib.Path(__file__).with_name("terminal-multimedia.py")
spec = importlib.util.spec_from_file_location("terminal_multimedia", MODULE_PATH)
terminal_multimedia = importlib.util.module_from_spec(spec)
spec.loader.exec_module(terminal_multimedia)


class MatchTracksTests(unittest.TestCase):
    def test_finds_song_names_case_insensitively_and_keeps_playlist_indexes(self):
        tracks = [
            "/music/Intro.mp3",
            "/music/La Canción.flac",
            "/music/otra-cancion.ogg",
        ]

        self.assertEqual(
            terminal_multimedia.match_tracks(tracks, "CANCIÓN"),
            [(1, "/music/La Canción.flac")],
        )

    def test_empty_query_returns_every_track(self):
        tracks = ["/music/Intro.mp3", "/music/Finale.flac"]

        self.assertEqual(
            terminal_multimedia.match_tracks(tracks, ""),
            list(enumerate(tracks)),
        )


class TimeFormatTests(unittest.TestCase):
    def test_formats_elapsed_time_as_hours_minutes_seconds(self):
        self.assertEqual(terminal_multimedia.fmt(0), "00:00:00")
        self.assertEqual(terminal_multimedia.fmt(3661.9), "01:01:01")


class FolderSelectionTests(unittest.TestCase):
    def test_flatten_rows_places_nested_tree_files_under_expanded_folder(self):
        with tempfile.TemporaryDirectory() as root:
            folder = pathlib.Path(root) / "Album"
            nested = folder / "Disc"
            nested.mkdir(parents=True)
            song = nested / "song.mp3"
            song.touch()
            rows = terminal_multimedia.flatten_folder_rows(
                [str(folder)], {0}, {str(folder): {str(song)}})
            self.assertEqual([row[0] for row in rows],
                             ["folder", "tree_dir", "tree_file"])
            self.assertEqual(rows[2][2:], (str(song), "song.mp3", True))

    def test_tree_lists_nested_directories_and_mark_state_of_audio(self):
        with tempfile.TemporaryDirectory() as root:
            nested = pathlib.Path(root) / "nested"
            nested.mkdir()
            audio = nested / "song.mp3"
            audio.touch()
            entries = terminal_multimedia.build_folder_tree(root, {str(audio)})
            self.assertEqual([(e[0], e[3], e[4]) for e in entries],
                             [("dir", "nested", None), ("file", "song.mp3", True)])

    def test_lists_visible_directories_and_collects_selected_folders(self):
        with tempfile.TemporaryDirectory() as root:
            root = pathlib.Path(root)
            album_a = root / "Album A"
            album_b = root / "Album B"
            album_a.mkdir()
            album_b.mkdir()
            (root / ".oculto").mkdir()
            (root / "suelto.mp3").touch()
            (album_a / "uno.mp3").touch()
            (album_b / "dos.flac").touch()

            self.assertEqual(
                terminal_multimedia.list_music_folders(str(root)),
                [str(album_a), str(album_b)],
            )
            self.assertEqual(
                terminal_multimedia.collect_selected_folders([str(album_b), str(album_a)]),
                [str(album_b / "dos.flac"), str(album_a / "uno.mp3")],
            )

    def test_toggles_an_individual_file_without_selecting_its_folder(self):
        selected_files = {}
        folder, song = "/music/Album", "/music/Album/song.mp3"

        terminal_multimedia.toggle_selected_file(folder, song, selected_files)
        self.assertEqual(selected_files, {folder: {song}})
        terminal_multimedia.toggle_selected_file(folder, song, selected_files)
        self.assertEqual(selected_files, {folder: set()})

    def test_setting_folder_state_applies_to_all_of_its_files(self):
        with tempfile.TemporaryDirectory() as root:
            folder = pathlib.Path(root) / "Album"
            folder.mkdir()
            first = folder / "uno.mp3"
            second = folder / "dos.mp3"
            first.touch()
            second.touch()
            selected_files = {}

            terminal_multimedia.set_folder_state(str(folder), True, selected_files)
            self.assertEqual(selected_files[str(folder)], {str(first), str(second)})
            terminal_multimedia.set_folder_state(str(folder), False, selected_files)
            self.assertEqual(selected_files[str(folder)], set())

    def test_lists_only_loose_root_audio_files(self):
        with tempfile.TemporaryDirectory() as root:
            album = pathlib.Path(root) / "Album"
            album.mkdir()
            loose = pathlib.Path(root) / "suelta.mp3"
            loose.touch()
            (album / "dentro.mp3").touch()

            self.assertEqual(
                terminal_multimedia.list_loose_tracks(root),
                [str(loose)],
            )

    def test_flatten_rows_shows_loose_songs_without_a_group_row(self):
        with tempfile.TemporaryDirectory() as root:
            loose = pathlib.Path(root) / "suelta.mp3"
            loose.touch()
            rows = terminal_multimedia.flatten_folder_rows(
                [], set(), {root: {str(loose)}}, root, [str(loose)])

            self.assertEqual([row[0] for row in rows], ["file_loose"])
            self.assertEqual(rows[0][2:], (str(loose), "suelta.mp3", True))

    def test_collects_loose_files_from_the_loose_group(self):
        with tempfile.TemporaryDirectory() as root:
            loose = pathlib.Path(root) / "suelta.mp3"
            other = pathlib.Path(root) / "otra.mp3"
            loose.touch()
            other.touch()

            self.assertEqual(
                terminal_multimedia.collect_marked_tracks(
                    [root], {root: {str(other), str(loose)}}),
                [str(other), str(loose)],
            )

    def test_collects_only_marked_files_from_marked_folders(self):
        with tempfile.TemporaryDirectory() as root:
            root = pathlib.Path(root)
            album_a = root / "Album A"
            album_b = root / "Album B"
            album_a.mkdir()
            album_b.mkdir()
            first = album_a / "uno.mp3"
            skipped = album_a / "dos.mp3"
            second = album_b / "tres.flac"
            first.touch()
            skipped.touch()
            second.touch()

            self.assertEqual(
                terminal_multimedia.collect_marked_tracks(
                    [str(album_a), str(album_b)],
                    {str(album_a): {str(first)}, str(album_b): {str(second)}},
                ),
                [str(first), str(second)],
            )


if __name__ == "__main__":
    unittest.main()
