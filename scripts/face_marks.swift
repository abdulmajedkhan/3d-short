// Prints the face landmarks of one photo as JSON. Runs on this Mac with Apple's Vision; nothing is uploaded.
import AppKit
import Vision

let url = URL(fileURLWithPath: CommandLine.arguments[1])
guard let image = NSImage(contentsOf: url), let cg = image.cgImage(forProposedRect: nil, context: nil, hints: nil) else {
    FileHandle.standardError.write("Cannot open the photo\n".data(using: .utf8)!); exit(1)
}
let request = VNDetectFaceLandmarksRequest()
try VNImageRequestHandler(cgImage: cg, options: [:]).perform([request])
let faces = (request.results ?? []).filter { $0.landmarks != nil }
var out: [String: Any] = ["size": [cg.width, cg.height], "faces": faces.count]
if let f = faces.max(by: { $0.boundingBox.width < $1.boundingBox.width }), let l = f.landmarks {
    let size = CGSize(width: cg.width, height: cg.height)
    func points(_ r: VNFaceLandmarkRegion2D?) -> [[Double]] {
        (r?.pointsInImage(imageSize: size) ?? []).map { [Double($0.x), Double(cg.height) - Double($0.y)] }
    }
    out["yaw"] = f.yaw?.doubleValue ?? 0
    out["quality"] = Double(f.confidence)
    out["marks"] = ["contour": points(l.faceContour), "eye_r": points(l.leftEye), "eye_l": points(l.rightEye),
                    "brow_r": points(l.leftEyebrow), "brow_l": points(l.rightEyebrow), "nose": points(l.nose),
                    "lips": points(l.outerLips), "lips_in": points(l.innerLips), "pupil_r": points(l.leftPupil), "pupil_l": points(l.rightPupil)]
}
print(String(data: try JSONSerialization.data(withJSONObject: out, options: [.sortedKeys]), encoding: .utf8)!)
