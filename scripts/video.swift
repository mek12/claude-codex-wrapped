// macOS'ta ffmpeg yoksa JPEG karelerden MP4 üretir. Kullanım: swift video.swift frames video.mp4 [music.wav]
import AVFoundation
import AppKit
let a=CommandLine.arguments,dir=a[1],out=URL(fileURLWithPath:a[2]+(a.count>3 ? ".silent.mp4" : "")),W=1080,H=1350
try? FileManager.default.removeItem(at:out)
let f=try! FileManager.default.contentsOfDirectory(atPath:dir).filter{$0.hasSuffix(".jpg")}.sorted()
let w=try! AVAssetWriter(outputURL:out,fileType:.mp4);w.shouldOptimizeForNetworkUse=true
let i=AVAssetWriterInput(mediaType:.video,outputSettings:[AVVideoCodecKey:AVVideoCodecType.h264,AVVideoWidthKey:W,AVVideoHeightKey:H,AVVideoColorPropertiesKey:[AVVideoColorPrimariesKey:AVVideoColorPrimaries_ITU_R_709_2,AVVideoTransferFunctionKey:AVVideoTransferFunction_ITU_R_709_2,AVVideoYCbCrMatrixKey:AVVideoYCbCrMatrix_ITU_R_709_2],AVVideoCompressionPropertiesKey:[AVVideoAverageBitRateKey:9_000_000,AVVideoProfileLevelKey:AVVideoProfileLevelH264HighAutoLevel]])
let ad=AVAssetWriterInputPixelBufferAdaptor(assetWriterInput:i,sourcePixelBufferAttributes:[kCVPixelBufferPixelFormatTypeKey as String:kCVPixelFormatType_32BGRA,kCVPixelBufferWidthKey as String:W,kCVPixelBufferHeightKey as String:H])
w.add(i);w.startWriting();w.startSession(atSourceTime:.zero)
let cs=CGColorSpace(name:CGColorSpace.sRGB)!
for(n,x)in f.enumerated(){autoreleasepool{
 while !i.isReadyForMoreMediaData{usleep(2000)}
 let img=NSBitmapImageRep(data:try! Data(contentsOf:URL(fileURLWithPath:dir+"/"+x)))!.cgImage!
 var b:CVPixelBuffer?;CVPixelBufferPoolCreatePixelBuffer(nil,ad.pixelBufferPool!,&b);CVPixelBufferLockBaseAddress(b!,[])
 let c=CGContext(data:CVPixelBufferGetBaseAddress(b!),width:W,height:H,bitsPerComponent:8,bytesPerRow:CVPixelBufferGetBytesPerRow(b!),space:cs,bitmapInfo:CGImageAlphaInfo.premultipliedFirst.rawValue|CGBitmapInfo.byteOrder32Little.rawValue)!
 c.draw(img,in:CGRect(x:0,y:0,width:W,height:H));CVPixelBufferUnlockBaseAddress(b!,[])
 if !ad.append(b!,withPresentationTime:CMTime(value:CMTimeValue(n),timescale:30)){print("append failed",w.error as Any);exit(1)}}}
i.markAsFinished();let s=DispatchSemaphore(value:0);w.finishWriting{s.signal()};s.wait();if w.status != .completed{print("yazılamadı",w.error as Any);exit(1)}
// Müziği AAC'ye çevirip videoyu yeniden kodlamadan ekler. Olmazsa sessiz videoyu bırakır.
if a.count>3{
 let fin=URL(fileURLWithPath:a[2]),aac=URL(fileURLWithPath:a[2]+".m4a"),p=Process()
 p.executableURL=URL(fileURLWithPath:"/usr/bin/afconvert");p.arguments=["-f","m4af","-d","aac","-b","192000",a[3],aac.path]
 var ok=false
 do{
  try p.run();p.waitUntilExit()
  let mix=AVMutableComposition()
  for(u,t)in[(out,AVMediaType.video),(aac,AVMediaType.audio)]{
   let s=AVURLAsset(url:u);guard let from=s.tracks(withMediaType:t).first,let to=mix.addMutableTrack(withMediaType:t,preferredTrackID:kCMPersistentTrackID_Invalid)else{throw CocoaError(.fileReadUnknown)}
   try to.insertTimeRange(CMTimeRange(start:.zero,duration:CMTimeMinimum(from.timeRange.duration,CMTime(value:CMTimeValue(f.count),timescale:30))),of:from,at:.zero)
  }
  if let e=AVAssetExportSession(asset:mix,presetName:AVAssetExportPresetPassthrough){
   e.outputURL=fin;e.outputFileType = .mp4;e.shouldOptimizeForNetworkUse=true
   let d=DispatchSemaphore(value:0);e.exportAsynchronously{d.signal()};d.wait();ok=e.status == .completed
  }
 }catch{}
 if !ok{print("UYARI: müzik eklenemedi, video sessiz");try? FileManager.default.removeItem(at:fin);try! FileManager.default.moveItem(at:out,to:fin)}
}
