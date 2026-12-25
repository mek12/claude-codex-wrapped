// macOS'ta ffmpeg yoksa JPEG karelerden MP4 üretir. Kullanım: swift video.swift kareler video.mp4
import AVFoundation
import AppKit
let a=CommandLine.arguments,dir=a[1],out=URL(fileURLWithPath:a[2]),W=1080,H=1350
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
