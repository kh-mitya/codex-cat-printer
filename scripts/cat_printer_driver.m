#import <AppKit/AppKit.h>
#import <CoreBluetooth/CoreBluetooth.h>
#import <Foundation/Foundation.h>

static const NSInteger kPaperWidth = 384;

static NSString *SafeString(id value) {
    return [value isKindOfClass:NSString.class] ? value : @"";
}

static double NumberValue(id value, double fallback) {
    return [value respondsToSelector:@selector(doubleValue)] ? [value doubleValue] : fallback;
}

static BOOL BoolValue(id value, BOOL fallback) {
    return [value respondsToSelector:@selector(boolValue)] ? [value boolValue] : fallback;
}

static BOOL IsKnownCatPrinterName(NSString *name) {
    NSString *upper = name.uppercaseString;
    if (upper.length == 0) return NO;
    NSArray<NSString *> *prefixes = @[
        @"GB01", @"GB02", @"GB03", @"GT01", @"YT01",
        @"MX05", @"MX06", @"MX08", @"MX10", @"MXTP", @"C9", @"PD01"
    ];
    for (NSString *prefix in prefixes) if ([upper hasPrefix:prefix]) return YES;
    return NO;
}

static BOOL UUIDListContains(NSArray<CBUUID *> *services, NSString *target) {
    for (CBUUID *uuid in services) {
        NSString *value = uuid.UUIDString.uppercaseString;
        NSString *shortTarget = target.uppercaseString;
        if ([value isEqualToString:shortTarget] ||
            [value hasPrefix:[NSString stringWithFormat:@"0000%@-", shortTarget]]) return YES;
    }
    return NO;
}

static uint8_t ReverseBits(uint8_t value) {
    value = ((value & 0xAA) >> 1) | ((value & 0x55) << 1);
    value = ((value & 0xCC) >> 2) | ((value & 0x33) << 2);
    return ((value & 0xF0) >> 4) | ((value & 0x0F) << 4);
}

static uint8_t CRC8(NSData *data) {
    uint8_t crc = 0;
    const uint8_t *bytes = data.bytes;
    for (NSUInteger i = 0; i < data.length; i++) {
        crc ^= bytes[i];
        for (NSUInteger bit = 0; bit < 8; bit++) {
            crc = (crc & 0x80) ? (uint8_t)((crc << 1) ^ 0x07) : (uint8_t)(crc << 1);
        }
    }
    return crc;
}

static NSData *Bytes(const uint8_t *bytes, NSUInteger length) {
    return [NSData dataWithBytes:bytes length:length];
}

static NSData *Command(uint8_t command, NSData *payload) {
    if (payload.length > 255) return nil;
    uint8_t header[] = {0x51, 0x78, command, 0x00, (uint8_t)payload.length, 0x00};
    uint8_t checksum = CRC8(payload);
    uint8_t end = 0xFF;
    NSMutableData *result = [NSMutableData dataWithBytes:header length:sizeof(header)];
    [result appendData:payload];
    [result appendBytes:&checksum length:1];
    [result appendBytes:&end length:1];
    return result;
}

static NSParagraphStyle *Paragraph(NSTextAlignment alignment, CGFloat lineSpacing) {
    NSMutableParagraphStyle *style = [[NSMutableParagraphStyle alloc] init];
    style.alignment = alignment;
    style.lineBreakMode = NSLineBreakByWordWrapping;
    style.lineSpacing = lineSpacing;
    return style;
}

static NSDictionary *TextAttributes(NSFont *font, NSTextAlignment alignment, CGFloat lineSpacing) {
    return @{
        NSFontAttributeName: font,
        NSForegroundColorAttributeName: NSColor.blackColor,
        NSParagraphStyleAttributeName: Paragraph(alignment, lineSpacing),
    };
}

static CGFloat TextHeight(NSString *text, NSDictionary *attributes, CGFloat width) {
    if (text.length == 0) return 0;
    NSRect bounds = [text boundingRectWithSize:NSMakeSize(width, CGFLOAT_MAX)
                                      options:NSStringDrawingUsesLineFragmentOrigin |
                                              NSStringDrawingUsesFontLeading
                                   attributes:attributes];
    return MAX(ceil(bounds.size.height), 1);
}

static void AddText(NSMutableArray *blocks, NSString *text, NSFont *font,
                    NSTextAlignment alignment, CGFloat spacingAfter) {
    if (text.length == 0) return;
    [blocks addObject:@{
        @"kind": @"text",
        @"text": text,
        @"attributes": TextAttributes(font, alignment, 2),
        @"spacing": @(spacingAfter),
    }];
}

static void AddRule(NSMutableArray *blocks, CGFloat spacingAfter) {
    [blocks addObject:@{@"kind": @"rule", @"spacing": @(spacingAfter)}];
}

static NSBitmapImageRep *CreateBitmap(NSInteger width, NSInteger height) {
    NSBitmapImageRep *bitmap = [[NSBitmapImageRep alloc]
        initWithBitmapDataPlanes:NULL
                      pixelsWide:width
                      pixelsHigh:height
                   bitsPerSample:8
                 samplesPerPixel:1
                        hasAlpha:NO
                        isPlanar:NO
                  colorSpaceName:NSCalibratedWhiteColorSpace
                     bytesPerRow:width
                    bitsPerPixel:8];
    if (bitmap) memset(bitmap.bitmapData, 0xFF, bitmap.bytesPerRow * height);
    return bitmap;
}

static NSBitmapImageRep *RenderTextJob(NSDictionary *job, NSError **error) {
    NSString *mode = SafeString(job[@"mode"]);
    BOOL compact = BoolValue(job[@"compact"], NO);
    BOOL border = [mode isEqualToString:@"label"] ||
                  ([mode isEqualToString:@"banner"] && BoolValue(job[@"boxed"], NO));
    CGFloat margin = border ? 24 : 18;
    CGFloat contentWidth = kPaperWidth - margin * 2;
    NSMutableArray *blocks = [NSMutableArray array];

    if ([mode isEqualToString:@"note"]) {
        AddText(blocks, SafeString(job[@"title"]),
                [NSFont boldSystemFontOfSize:compact ? 25 : 30], NSTextAlignmentCenter, 10);
        if (SafeString(job[@"title"]).length) AddRule(blocks, 10);
        AddText(blocks, SafeString(job[@"body"]),
                [NSFont systemFontOfSize:compact ? 18 : 22], NSTextAlignmentLeft, 12);
        AddText(blocks, SafeString(job[@"footer"]),
                [NSFont systemFontOfSize:15], NSTextAlignmentCenter, 0);
    } else if ([mode isEqualToString:@"checklist"]) {
        NSString *title = SafeString(job[@"title"]);
        AddText(blocks, title.length ? title : @"Checklist",
                [NSFont boldSystemFontOfSize:29], NSTextAlignmentCenter, 10);
        AddRule(blocks, 8);
        NSArray *items = [job[@"items"] isKindOfClass:NSArray.class] ? job[@"items"] : @[];
        NSArray *checkedArray = [job[@"checked"] isKindOfClass:NSArray.class] ? job[@"checked"] : @[];
        NSSet *checked = [NSSet setWithArray:checkedArray];
        for (NSUInteger index = 0; index < items.count; index++) {
            NSString *item = SafeString(items[index]);
            NSString *mark = [checked containsObject:@(index)] ? @"☑" : @"☐";
            AddText(blocks, [NSString stringWithFormat:@"%@  %@", mark, item],
                    [NSFont systemFontOfSize:22], NSTextAlignmentLeft, 7);
        }
    } else if ([mode isEqualToString:@"receipt"]) {
        NSString *title = SafeString(job[@"title"]);
        AddText(blocks, title.length ? title : @"Receipt",
                [NSFont boldSystemFontOfSize:28], NSTextAlignmentCenter, 9);
        AddRule(blocks, 7);
        NSArray *lines = [job[@"lines"] isKindOfClass:NSArray.class] ? job[@"lines"] : @[];
        NSFont *pairFont = [NSFont monospacedSystemFontOfSize:20 weight:NSFontWeightRegular];
        for (id item in lines) {
            if (![item isKindOfClass:NSDictionary.class]) continue;
            [blocks addObject:@{
                @"kind": @"pair",
                @"label": SafeString(item[@"label"]),
                @"value": SafeString(item[@"value"]),
                @"font": pairFont,
                @"spacing": @6,
            }];
        }
        AddRule(blocks, 8);
        AddText(blocks, SafeString(job[@"footer"]),
                [NSFont systemFontOfSize:16], NSTextAlignmentCenter, 0);
    } else if ([mode isEqualToString:@"label"]) {
        AddText(blocks, SafeString(job[@"title"]),
                [NSFont boldSystemFontOfSize:36], NSTextAlignmentCenter, 9);
        AddText(blocks, SafeString(job[@"body"]),
                [NSFont systemFontOfSize:22], NSTextAlignmentCenter, 0);
    } else if ([mode isEqualToString:@"banner"]) {
        NSString *text = SafeString(job[@"text"]);
        CGFloat size = text.length > 40 ? 36 : (text.length > 20 ? 43 : 52);
        AddText(blocks, text, [NSFont boldSystemFontOfSize:size], NSTextAlignmentCenter, 10);
        AddText(blocks, SafeString(job[@"subtitle"]),
                [NSFont systemFontOfSize:23], NSTextAlignmentCenter, 0);
    } else {
        if (error) *error = [NSError errorWithDomain:@"CatPrinter" code:10
            userInfo:@{NSLocalizedDescriptionKey: @"Unsupported text mode"}];
        return nil;
    }

    CGFloat totalHeight = margin * 2;
    for (NSDictionary *block in blocks) {
        NSString *kind = block[@"kind"];
        if ([kind isEqualToString:@"text"]) {
            totalHeight += TextHeight(block[@"text"], block[@"attributes"], contentWidth);
        } else if ([kind isEqualToString:@"pair"]) {
            NSDictionary *leftAttrs = TextAttributes(block[@"font"], NSTextAlignmentLeft, 1);
            NSDictionary *rightAttrs = TextAttributes(block[@"font"], NSTextAlignmentRight, 1);
            CGFloat leftHeight = TextHeight(block[@"label"], leftAttrs, contentWidth * 0.62);
            CGFloat rightHeight = TextHeight(block[@"value"], rightAttrs, contentWidth * 0.34);
            totalHeight += MAX(leftHeight, rightHeight);
        } else {
            totalHeight += 7;
        }
        totalHeight += [block[@"spacing"] doubleValue];
    }
    totalHeight = MAX(80, MIN(4096, ceil(totalHeight)));

    NSBitmapImageRep *bitmap = CreateBitmap(kPaperWidth, (NSInteger)totalHeight);
    if (!bitmap) return nil;
    [NSGraphicsContext saveGraphicsState];
    NSGraphicsContext *context = [NSGraphicsContext graphicsContextWithBitmapImageRep:bitmap];
    context.shouldAntialias = YES;
    [NSGraphicsContext setCurrentContext:context];

    if (border) {
        [NSColor.blackColor setStroke];
        NSBezierPath *path = [NSBezierPath bezierPathWithRoundedRect:NSMakeRect(7, 7, kPaperWidth - 14, totalHeight - 14)
                                                             xRadius:10 yRadius:10];
        path.lineWidth = 3;
        [path stroke];
    }

    CGFloat cursor = totalHeight - margin;
    for (NSDictionary *block in blocks) {
        NSString *kind = block[@"kind"];
        if ([kind isEqualToString:@"text"]) {
            CGFloat height = TextHeight(block[@"text"], block[@"attributes"], contentWidth);
            cursor -= height;
            [block[@"text"] drawWithRect:NSMakeRect(margin, cursor, contentWidth, height)
                                  options:NSStringDrawingUsesLineFragmentOrigin |
                                          NSStringDrawingUsesFontLeading
                               attributes:block[@"attributes"]];
        } else if ([kind isEqualToString:@"pair"]) {
            CGFloat leftWidth = contentWidth * 0.62;
            CGFloat gap = contentWidth * 0.04;
            CGFloat rightWidth = contentWidth - leftWidth - gap;
            NSDictionary *leftAttrs = TextAttributes(block[@"font"], NSTextAlignmentLeft, 1);
            NSDictionary *rightAttrs = TextAttributes(block[@"font"], NSTextAlignmentRight, 1);
            CGFloat height = MAX(TextHeight(block[@"label"], leftAttrs, leftWidth),
                                 TextHeight(block[@"value"], rightAttrs, rightWidth));
            cursor -= height;
            [block[@"label"] drawWithRect:NSMakeRect(margin, cursor, leftWidth, height)
                                   options:NSStringDrawingUsesLineFragmentOrigin
                                attributes:leftAttrs];
            [block[@"value"] drawWithRect:NSMakeRect(margin + leftWidth + gap, cursor, rightWidth, height)
                                   options:NSStringDrawingUsesLineFragmentOrigin
                                attributes:rightAttrs];
        } else {
            cursor -= 7;
            [NSColor.blackColor setStroke];
            NSBezierPath *line = [NSBezierPath bezierPath];
            [line moveToPoint:NSMakePoint(margin, cursor + 3)];
            [line lineToPoint:NSMakePoint(kPaperWidth - margin, cursor + 3)];
            line.lineWidth = 1.5;
            CGFloat dash[] = {5, 4};
            [line setLineDash:dash count:2 phase:0];
            [line stroke];
        }
        cursor -= [block[@"spacing"] doubleValue];
    }

    [context flushGraphics];
    [NSGraphicsContext restoreGraphicsState];
    return bitmap;
}

static NSBitmapImageRep *RenderImageJob(NSDictionary *job, NSError **error) {
    NSString *path = SafeString(job[@"path"]);
    NSImage *image = [[NSImage alloc] initWithContentsOfFile:path];
    if (!image || image.size.width <= 0 || image.size.height <= 0) {
        if (error) *error = [NSError errorWithDomain:@"CatPrinter" code:11
            userInfo:@{NSLocalizedDescriptionKey: @"Unable to read image file"}];
        return nil;
    }

    NSString *fit = SafeString(job[@"fit"]);
    BOOL fill = [fit isEqualToString:@"fill"];
    NSString *caption = SafeString(job[@"caption"]);
    CGFloat captionHeight = caption.length ? 52 : 0;
    CGFloat imageHeight = fill ? 384 : round(kPaperWidth * image.size.height / image.size.width);
    imageHeight = MAX(40, MIN(1800, imageHeight));
    NSInteger canvasHeight = (NSInteger)ceil(imageHeight + captionHeight);
    NSBitmapImageRep *bitmap = CreateBitmap(kPaperWidth, canvasHeight);

    [NSGraphicsContext saveGraphicsState];
    NSGraphicsContext *context = [NSGraphicsContext graphicsContextWithBitmapImageRep:bitmap];
    context.imageInterpolation = NSImageInterpolationHigh;
    [NSGraphicsContext setCurrentContext:context];

    NSRect destination = NSMakeRect(0, captionHeight, kPaperWidth, imageHeight);
    NSRect source = NSMakeRect(0, 0, image.size.width, image.size.height);
    if (fill) {
        CGFloat sourceRatio = image.size.width / image.size.height;
        if (sourceRatio > 1.0) {
            CGFloat newWidth = image.size.height;
            source.origin.x = (image.size.width - newWidth) / 2;
            source.size.width = newWidth;
        } else {
            CGFloat newHeight = image.size.width;
            source.origin.y = (image.size.height - newHeight) / 2;
            source.size.height = newHeight;
        }
    }
    [image drawInRect:destination fromRect:source operation:NSCompositingOperationCopy fraction:1.0
       respectFlipped:NO hints:nil];

    if (caption.length) {
        NSDictionary *attrs = TextAttributes([NSFont systemFontOfSize:20], NSTextAlignmentCenter, 1);
        [caption drawWithRect:NSMakeRect(14, 8, kPaperWidth - 28, captionHeight - 10)
                      options:NSStringDrawingUsesLineFragmentOrigin
                   attributes:attrs];
    }
    [context flushGraphics];
    [NSGraphicsContext restoreGraphicsState];
    return bitmap;
}

static NSBitmapImageRep *RenderJob(NSDictionary *job, NSError **error) {
    NSString *mode = SafeString(job[@"mode"]);
    if ([mode isEqualToString:@"image"]) return RenderImageJob(job, error);
    if ([mode isEqualToString:@"feed"]) {
        NSInteger rows = (NSInteger)round(MAX(2, MIN(80, NumberValue(job[@"millimeters"], 15))) * 8.0);
        return CreateBitmap(kPaperWidth, rows);
    }
    return RenderTextJob(job, error);
}

static NSData *RasterRow(NSBitmapImageRep *bitmap, NSInteger y, NSDictionary *job) {
    NSInteger packedWidth = kPaperWidth / 8;
    NSMutableData *row = [NSMutableData dataWithLength:packedWidth];
    uint8_t *out = row.mutableBytes;
    const uint8_t *pixels = bitmap.bitmapData + y * bitmap.bytesPerRow;
    BOOL ordered = [SafeString(job[@"dither"]) isEqualToString:@"ordered"] ||
                   [SafeString(job[@"mode"]) isEqualToString:@"image"] && job[@"dither"] == nil;
    BOOL invert = BoolValue(job[@"invert"], NO);
    const uint8_t bayer[4][4] = {
        {0, 8, 2, 10}, {12, 4, 14, 6}, {3, 11, 1, 9}, {15, 7, 13, 5}
    };
    for (NSInteger x = 0; x < kPaperWidth; x++) {
        uint8_t value = pixels[x];
        if (invert) value = 255 - value;
        NSInteger threshold = ordered ? (NSInteger)((bayer[y % 4][x % 4] + 0.5) * 255.0 / 16.0) : 150;
        if (value < threshold) out[x / 8] |= (uint8_t)(1 << (7 - (x % 8)));
    }
    for (NSInteger index = 0; index < packedWidth; index++) out[index] = ReverseBits(out[index]);
    return row;
}

static NSArray<NSData *> *BuildPackets(NSDictionary *job, NSBitmapImageRep *bitmap) {
    NSMutableArray<NSData *> *packets = [NSMutableArray array];
    uint8_t zero = 0x00;
    uint8_t dpi = 50;
    uint8_t speed = 32;
    double density = MAX(0.15, MIN(0.9, NumberValue(job[@"density"], 0.32)));
    uint16_t energyValue = (uint16_t)round(density * 65535.0);
    uint8_t energy[] = {(uint8_t)(energyValue & 0xFF), (uint8_t)(energyValue >> 8)};
    uint8_t apply = 0x01;
    uint8_t latticeStart[] = {0xAA,0x55,0x17,0x38,0x44,0x5F,0x5F,0x5F,0x44,0x38,0x2C};
    uint8_t latticeEnd[] = {0xAA,0x55,0x17,0,0,0,0,0,0,0,0x17};

    [packets addObject:Command(0xA3, Bytes(&zero, 1))];
    [packets addObject:Command(0xA3, Bytes(&zero, 1))];
    [packets addObject:Command(0xA4, Bytes(&dpi, 1))];
    [packets addObject:Command(0xBD, Bytes(&speed, 1))];
    [packets addObject:Command(0xAF, Bytes(energy, 2))];
    [packets addObject:Command(0xBE, Bytes(&apply, 1))];
    [packets addObject:Command(0xA9, Bytes(&zero, 1))];
    [packets addObject:Command(0xA6, Bytes(latticeStart, sizeof(latticeStart)))];

    for (NSInteger y = 0; y < bitmap.pixelsHigh; y++) {
        [packets addObject:Command(0xA2, RasterRow(bitmap, y, job))];
    }
    [packets addObject:Command(0xA6, Bytes(latticeEnd, sizeof(latticeEnd)))];
    uint8_t finishSpeed = 8;
    [packets addObject:Command(0xBD, Bytes(&finishSpeed, 1))];

    if (![SafeString(job[@"mode"]) isEqualToString:@"feed"]) {
        NSData *blank = [NSMutableData dataWithLength:kPaperWidth / 8];
        for (NSUInteger i = 0; i < 72; i++) [packets addObject:Command(0xA2, blank)];
    }
    [packets addObject:Command(0xA3, Bytes(&zero, 1))];
    return packets;
}

static NSDictionary *ReadJobFromStdin(NSError **error) {
    NSData *data = [[NSFileHandle fileHandleWithStandardInput] readDataToEndOfFile];
    if (data.length == 0) {
        if (error) *error = [NSError errorWithDomain:@"CatPrinter" code:12
            userInfo:@{NSLocalizedDescriptionKey: @"Expected a JSON job on stdin"}];
        return nil;
    }
    id object = [NSJSONSerialization JSONObjectWithData:data options:0 error:error];
    return [object isKindOfClass:NSDictionary.class] ? object : nil;
}

static void PrintJSON(NSDictionary *object) {
    NSData *data = [NSJSONSerialization dataWithJSONObject:object options:0 error:nil];
    fwrite(data.bytes, 1, data.length, stdout);
    fputc('\n', stdout);
    fflush(stdout);
}

typedef NS_ENUM(NSInteger, PrinterSessionMode) {
    PrinterSessionModePrint = 0,
    PrinterSessionModeStatus = 1,
    PrinterSessionModeList = 2,
};

@interface PrinterSession : NSObject <CBCentralManagerDelegate, CBPeripheralDelegate>
@property(nonatomic, strong) CBCentralManager *manager;
@property(nonatomic, strong) CBPeripheral *printer;
@property(nonatomic, strong) CBCharacteristic *writeCharacteristic;
@property(nonatomic, strong) NSArray<NSData *> *packets;
@property(nonatomic) NSUInteger packetIndex;
@property(nonatomic) BOOL paused;
@property(nonatomic) BOOL printing;
@property(nonatomic) PrinterSessionMode mode;
@property(nonatomic, copy) NSString *selector;
@property(nonatomic, strong) NSMutableDictionary<NSString *, NSDictionary *> *candidates;
@property(nonatomic, strong) NSNumber *lastRSSI;
@end

@implementation PrinterSession

- (instancetype)initWithPackets:(NSArray<NSData *> *)packets
                            mode:(PrinterSessionMode)mode
                        selector:(NSString *)selector {
    self = [super init];
    if (self) {
        _packets = packets;
        _mode = mode;
        _selector = selector ?: @"";
        _candidates = [NSMutableDictionary dictionary];
        _manager = [[CBCentralManager alloc] initWithDelegate:self queue:nil];
        NSInteger timeout = mode == PrinterSessionModeList ? 8 : (mode == PrinterSessionModeStatus ? 12 : 40);
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW, timeout * NSEC_PER_SEC),
                       dispatch_get_main_queue(), ^{
            if (self.mode == PrinterSessionModeList) {
                NSArray *printers = [self.candidates.allValues sortedArrayUsingComparator:
                    ^NSComparisonResult(NSDictionary *left, NSDictionary *right) {
                        return [SafeString(left[@"name"]) localizedCaseInsensitiveCompare:SafeString(right[@"name"])];
                    }];
                PrintJSON(@{@"ok": @YES, @"count": @(printers.count), @"printers": printers});
                exit(0);
            }
            if (self.mode == PrinterSessionModeStatus) {
                PrintJSON(@{@"ok": @YES, @"found": @NO, @"selector": self.selector ?: @""});
                exit(0);
            }
            fprintf(stderr, "Compatible printer timed out. Turn it on and close its phone app.\n");
            exit(20);
        });
    }
    return self;
}

- (BOOL)name:(NSString *)name identifier:(NSString *)identifier matchesSelector:(NSString *)selector {
    if (selector.length == 0) return YES;
    if ([identifier caseInsensitiveCompare:selector] == NSOrderedSame) return YES;
    return [name rangeOfString:selector options:(NSCaseInsensitiveSearch | NSAnchoredSearch)].location != NSNotFound;
}

- (void)centralManagerDidUpdateState:(CBCentralManager *)central {
    if (central.state == CBManagerStatePoweredOn) {
        [central scanForPeripheralsWithServices:nil
                                        options:@{CBCentralManagerScanOptionAllowDuplicatesKey: @NO}];
    } else if (central.state == CBManagerStateUnauthorized) {
        fprintf(stderr, "Bluetooth permission is not granted to Codex.\n");
        exit(21);
    } else if (central.state == CBManagerStateUnsupported) {
        fprintf(stderr, "Bluetooth is unavailable on this Mac.\n");
        exit(22);
    }
}

- (void)centralManager:(CBCentralManager *)central
 didDiscoverPeripheral:(CBPeripheral *)peripheral
     advertisementData:(NSDictionary<NSString *, id> *)advertisementData
                  RSSI:(NSNumber *)RSSI {
    NSString *name = advertisementData[CBAdvertisementDataLocalNameKey] ?: peripheral.name;
    name = name ?: @"Unknown";
    NSString *identifier = peripheral.identifier.UUIDString;
    NSArray<CBUUID *> *services = advertisementData[CBAdvertisementDataServiceUUIDsKey] ?: @[];
    BOOL advertisesAF30 = UUIDListContains(services, @"AF30");
    BOOL advertisesAE30 = UUIDListContains(services, @"AE30");
    BOOL knownName = IsKnownCatPrinterName(name);
    BOOL matchesSelector = [self name:name identifier:identifier matchesSelector:self.selector];
    BOOL likelyCandidate = advertisesAF30 || advertisesAE30 || knownName;

    if (!likelyCandidate && !(self.selector.length && matchesSelector)) return;
    self.lastRSSI = RSSI;

    NSMutableArray<NSString *> *serviceNames = [NSMutableArray array];
    for (CBUUID *uuid in services) [serviceNames addObject:uuid.UUIDString];
    NSDictionary *candidate = @{
        @"name": name,
        @"identifier": identifier,
        @"rssi": RSSI,
        @"advertised_services": serviceNames,
        @"advertises_af30": @(advertisesAF30),
        @"advertises_ae30": @(advertisesAE30),
        @"known_model_name": @(knownName),
    };

    if (self.mode == PrinterSessionModeList) {
        self.candidates[identifier] = candidate;
        return;
    }

    if (!matchesSelector) return;

    if (self.mode == PrinterSessionModeStatus) {
        [central stopScan];
        NSMutableDictionary *result = [candidate mutableCopy];
        result[@"ok"] = @YES;
        result[@"found"] = @YES;
        PrintJSON(result);
        exit(0);
    }

    [central stopScan];
    self.printer = peripheral;
    peripheral.delegate = self;
    [central connectPeripheral:peripheral options:nil];
}

- (void)centralManager:(CBCentralManager *)central didConnectPeripheral:(CBPeripheral *)peripheral {
    [peripheral discoverServices:@[
        [CBUUID UUIDWithString:@"AE30"], [CBUUID UUIDWithString:@"AF30"]
    ]];
}

- (void)centralManager:(CBCentralManager *)central
 didFailToConnectPeripheral:(CBPeripheral *)peripheral error:(NSError *)error {
    fprintf(stderr, "Could not connect to printer: %s\n", error.localizedDescription.UTF8String);
    exit(23);
}

- (void)peripheral:(CBPeripheral *)peripheral didDiscoverServices:(NSError *)error {
    if (error || peripheral.services.count == 0) {
        fprintf(stderr, "Cat/Meow AE30 or AF30 print service was not found.\n");
        exit(24);
    }
    CBService *printService = nil;
    for (CBService *service in peripheral.services) {
        NSString *uuid = service.UUID.UUIDString;
        if ([uuid caseInsensitiveCompare:@"AE30"] == NSOrderedSame) {
            printService = service;
            break;
        }
        if (!printService && [uuid caseInsensitiveCompare:@"AF30"] == NSOrderedSame) {
            printService = service;
        }
    }
    if (!printService) {
        fprintf(stderr, "Connected device does not expose a Cat/Meow print service.\n");
        exit(24);
    }
    [peripheral discoverCharacteristics:@[
        [CBUUID UUIDWithString:@"AE01"], [CBUUID UUIDWithString:@"AE02"]
    ] forService:printService];
}

- (void)peripheral:(CBPeripheral *)peripheral
 didDiscoverCharacteristicsForService:(CBService *)service error:(NSError *)error {
    if (error) {
        fprintf(stderr, "Could not discover Cat/Meow printer channels.\n");
        exit(25);
    }
    for (CBCharacteristic *characteristic in service.characteristics) {
        if ([characteristic.UUID.UUIDString isEqualToString:@"AE01"]) {
            self.writeCharacteristic = characteristic;
        } else if ([characteristic.UUID.UUIDString isEqualToString:@"AE02"]) {
            [peripheral setNotifyValue:YES forCharacteristic:characteristic];
        }
    }
    if (self.writeCharacteristic && !self.printing) {
        self.printing = YES;
        [self sendNext];
    }
}

- (void)peripheral:(CBPeripheral *)peripheral
 didUpdateValueForCharacteristic:(CBCharacteristic *)characteristic error:(NSError *)error {
    NSData *data = characteristic.value;
    const uint8_t pause[] = {0x51,0x78,0xAE,0x01,0x01,0x00,0x10,0x70,0xFF};
    const uint8_t resume[] = {0x51,0x78,0xAE,0x01,0x01,0x00,0x00,0x00,0xFF};
    if ([data isEqualToData:Bytes(pause, sizeof(pause))]) self.paused = YES;
    if ([data isEqualToData:Bytes(resume, sizeof(resume))]) self.paused = NO;
}

- (void)sendNext {
    if (self.paused || !self.printer.canSendWriteWithoutResponse) {
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 80 * NSEC_PER_MSEC),
                       dispatch_get_main_queue(), ^{ [self sendNext]; });
        return;
    }
    if (self.packetIndex >= self.packets.count) {
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 1500 * NSEC_PER_MSEC),
                       dispatch_get_main_queue(), ^{
            [self.manager cancelPeripheralConnection:self.printer];
            PrintJSON(@{
                @"ok": @YES,
                @"printed": @YES,
                @"name": self.printer.name ?: @"Cat printer",
                @"identifier": self.printer.identifier.UUIDString,
                @"rssi": self.lastRSSI ?: @0,
                @"packets": @(self.packets.count),
            });
            exit(0);
        });
        return;
    }
    NSData *packet = self.packets[self.packetIndex++];
    [self.printer writeValue:packet forCharacteristic:self.writeCharacteristic
                        type:CBCharacteristicWriteWithoutResponse];
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 22 * NSEC_PER_MSEC),
                   dispatch_get_main_queue(), ^{ [self sendNext]; });
}

@end


int main(int argc, const char *argv[]) {
    @autoreleasepool {
        if (argc < 2) {
            fprintf(stderr, "Usage: cat-printer-driver list | status [NAME_OR_UUID] | print | render OUTPUT.png\n");
            return 2;
        }
        NSString *command = [NSString stringWithUTF8String:argv[1]];
        if ([command isEqualToString:@"list"] || [command isEqualToString:@"status"]) {
            NSString *selector = @"";
            if (argc >= 3) selector = [NSString stringWithUTF8String:argv[2]];
            if (selector.length == 0) {
                selector = NSProcessInfo.processInfo.environment[@"CAT_PRINTER_SELECTOR"] ?: @"";
            }
            PrinterSessionMode mode = [command isEqualToString:@"list"]
                ? PrinterSessionModeList : PrinterSessionModeStatus;
            PrinterSession *session = [[PrinterSession alloc] initWithPackets:nil
                                                                         mode:mode
                                                                     selector:selector];
            (void)session;
            [[NSRunLoop mainRunLoop] run];
            return 0;
        }

        NSError *error = nil;
        NSDictionary *job = ReadJobFromStdin(&error);
        if (!job) {
            fprintf(stderr, "%s\n", (error.localizedDescription ?: @"Invalid JSON job").UTF8String);
            return 3;
        }
        NSBitmapImageRep *bitmap = RenderJob(job, &error);
        if (!bitmap) {
            fprintf(stderr, "%s\n", (error.localizedDescription ?: @"Render failed").UTF8String);
            return 4;
        }

        if ([command isEqualToString:@"render"]) {
            if (argc < 3) {
                fprintf(stderr, "render requires an output PNG path\n");
                return 5;
            }
            NSData *png = [bitmap representationUsingType:NSBitmapImageFileTypePNG properties:@{}];
            NSString *path = [NSString stringWithUTF8String:argv[2]];
            if (![png writeToFile:path options:NSDataWritingAtomic error:&error]) {
                fprintf(stderr, "%s\n", error.localizedDescription.UTF8String);
                return 6;
            }
            PrintJSON(@{@"ok": @YES, @"rendered": @YES, @"path": path,
                        @"width": @(bitmap.pixelsWide), @"height": @(bitmap.pixelsHigh)});
            return 0;
        }
        if (![command isEqualToString:@"print"]) {
            fprintf(stderr, "Unknown command: %s\n", command.UTF8String);
            return 7;
        }

        NSArray<NSData *> *packets = BuildPackets(job, bitmap);
        NSString *selector = SafeString(job[@"printer"]);
        if (selector.length == 0) {
            selector = NSProcessInfo.processInfo.environment[@"CAT_PRINTER_SELECTOR"] ?: @"";
        }
        PrinterSession *session = [[PrinterSession alloc] initWithPackets:packets
                                                                     mode:PrinterSessionModePrint
                                                                 selector:selector];
        (void)session;
        [[NSRunLoop mainRunLoop] run];
    }
    return 0;
}
