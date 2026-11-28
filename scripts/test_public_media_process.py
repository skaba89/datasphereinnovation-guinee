import pathlib
import tempfile
import unittest
from PIL import Image, PngImagePlugin
from public_media_process import process

class MediaTests(unittest.TestCase):
    def test_processing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp)
            source=root/"image.png"
            metadata=PngImagePlugin.PngInfo()
            metadata.add_text("private","synthetic metadata")
            Image.new("RGB",(1600,900),"#1249A0").save(source,pnginfo=metadata)
            out=root/"draft"
            result=process(source,out,"sector")
            self.assertFalse(result["publication_authorized"])
            self.assertEqual(result["rights_review"],"PENDING")
            for item in result["files"]:
                with Image.open(out/item["name"]) as image:
                    image.load()
                    self.assertEqual(image.format,"WEBP")
                    self.assertNotIn("exif",image.info)
                    self.assertNotIn("private",image.info)
                    self.assertLessEqual(image.width,1200)
                self.assertLessEqual(item["bytes"],120*1024 if item["name"]=="image.webp" else 20*1024)
            with self.assertRaises(FileExistsError):
                process(source,out,"sector")
            invalid=root/"invalid.png"
            invalid.write_bytes(b"not an image")
            with self.assertRaises(OSError):
                process(invalid,root/"invalid-out","photo")
            self.assertFalse((root/"invalid-out").exists())
            big=root/"big.png"
            Image.new("RGB",(5000,4000)).save(big)
            with self.assertRaises(ValueError):
                process(big,root/"big-out","photo")
            self.assertFalse((root/"big-out").exists())

if __name__=="__main__":
    unittest.main()
