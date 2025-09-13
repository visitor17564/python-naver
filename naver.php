<?

namespace SuperMBT\res\AptCode;

// 필요한 클래스들 include
require_once($_SERVER["DOCUMENT_ROOT"] . "/inc/DBUtil.php");
require_once($_SERVER["DOCUMENT_ROOT"] . "/SuperMBT/res/AptCode/AptService.php");

//임시 에러표시
error_reporting(E_ALL & ~E_NOTICE);
ini_set('display_errors', '1');


class NaverService extends AptService
{
    private static $lastRequestTime = 0;
    private static $requestDelay = 5; // 5초 간격으로 증가
    private static $cookieJar = null; // 쿠키 저장
    
    // NaverService 클래스의 구현
    public function __construct()
    {
        // 부모 클래스의 생성자 호출하여 DB 연결 초기화
        parent::__construct();
        
        // 쿠키 파일 초기화
        if (self::$cookieJar === null) {
            self::$cookieJar = tempnam(sys_get_temp_dir(), 'naver_cookies');
        }
    }
    
    /**
     * 요청 간격 제어를 위한 지연 처리
     */
    private function rateLimit()
    {
        $currentTime = time();
        $timeSinceLastRequest = $currentTime - self::$lastRequestTime;
        
        if ($timeSinceLastRequest < self::$requestDelay) {
            $sleepTime = self::$requestDelay - $timeSinceLastRequest;
            sleep($sleepTime);
        }
        
        self::$lastRequestTime = time();
    }
    
    /**
     * 네이버 메인 페이지 방문하여 세션 쿠키 획득
     */
    private function initializeSession()
    {
        $ch = curl_init();
        curl_setopt($ch, CURLOPT_URL, 'https://new.land.naver.com/');
        curl_setopt($ch, CURLOPT_RETURNTRANSFER, true);
        curl_setopt($ch, CURLOPT_SSL_VERIFYPEER, false);
        curl_setopt($ch, CURLOPT_SSL_VERIFYHOST, false);
        curl_setopt($ch, CURLOPT_COOKIEJAR, self::$cookieJar);
        curl_setopt($ch, CURLOPT_COOKIEFILE, self::$cookieJar);
        curl_setopt($ch, CURLOPT_USERAGENT, 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36');
        curl_setopt($ch, CURLOPT_HTTPHEADER, [
            'Accept: text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language: ko-KR,ko;q=0.9,en;q=0.8',
            'Accept-Encoding: gzip, deflate, br',
            'Connection: keep-alive',
            'Upgrade-Insecure-Requests: 1'
        ]);
        curl_setopt($ch, CURLOPT_ENCODING, 'gzip, deflate');
        curl_setopt($ch, CURLOPT_FOLLOWLOCATION, true);
        
        $response = curl_exec($ch);
        curl_close($ch);
        
        // 1초 대기 후 다음 요청
        sleep(1);
    }
    
    /**
     * 공통 cURL 헤더 설정
     */
    private function getCommonHeaders($referer = 'https://new.land.naver.com/')
    {
        return [
            'Accept: application/json, text/plain, */*',
            'Accept-Language: ko-KR,ko;q=0.9,en;q=0.8',
            'Accept-Encoding: gzip, deflate, br',
            'Referer: ' . $referer,
            'Origin: https://new.land.naver.com',
            'Cache-Control: no-cache',
            'Connection: keep-alive',
            'X-Requested-With: XMLHttpRequest'
        ];
    }

    /**
     * 네이버 메인 페이지 방문하여 쿠키 획득
     */
    private function getNaverCookies()
    {
        $ch = curl_init();
        curl_setopt($ch, CURLOPT_URL, 'https://land.naver.com/');
        curl_setopt($ch, CURLOPT_RETURNTRANSFER, true);
        curl_setopt($ch, CURLOPT_HEADER, true);
        curl_setopt($ch, CURLOPT_NOBODY, true);
        curl_setopt($ch, CURLOPT_SSL_VERIFYPEER, false);
        curl_setopt($ch, CURLOPT_SSL_VERIFYHOST, false);
        curl_setopt($ch, CURLOPT_TIMEOUT, 30);
        curl_setopt($ch, CURLOPT_USERAGENT, 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36');
        curl_setopt($ch, CURLOPT_FOLLOWLOCATION, true);
        
        $response = curl_exec($ch);
        $cookies = '';
        
        if ($response) {
            preg_match_all('/Set-Cookie:\s*([^;]+)/i', $response, $matches);
            if (!empty($matches[1])) {
                $cookies = implode('; ', $matches[1]);
            }
        }
        
        curl_close($ch);
        return $cookies;
    }

    public function getNaverBaseInfo($complexId)
    {
        $result = new AptResult();
        
        // Rate limiting 적용
        $this->rateLimit();
        
        // 세션 초기화 (쿠키 획득)
        $this->initializeSession();
        
        // 검색어 URL 인코딩
        $url = "https://new.land.naver.com/api/complexes/overview/{$complexId}";

        // cURL 초기화
        $ch = curl_init();

        // cURL 옵션 설정 - 쿠키와 함께
        curl_setopt($ch, CURLOPT_URL, $url);
        curl_setopt($ch, CURLOPT_RETURNTRANSFER, true);
        curl_setopt($ch, CURLOPT_SSL_VERIFYPEER, false);
        curl_setopt($ch, CURLOPT_SSL_VERIFYHOST, false);
        curl_setopt($ch, CURLOPT_TIMEOUT, 45);
        curl_setopt($ch, CURLOPT_CONNECTTIMEOUT, 30);
        curl_setopt($ch, CURLOPT_USERAGENT, 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36');
        curl_setopt($ch, CURLOPT_HTTPHEADER, $this->getCommonHeaders('https://new.land.naver.com/complexes/' . $complexId));
        curl_setopt($ch, CURLOPT_ENCODING, 'gzip, deflate');
        curl_setopt($ch, CURLOPT_HTTP_VERSION, CURL_HTTP_VERSION_1_1);
        curl_setopt($ch, CURLOPT_COOKIEJAR, self::$cookieJar); // 쿠키 저장
        curl_setopt($ch, CURLOPT_COOKIEFILE, self::$cookieJar); // 쿠키 사용

        // cURL 실행 및 결과 저장
        $response = curl_exec($ch);
        
        // 에러 체크
        if (curl_error($ch)) {
            $result->status = 500;
            $result->message = 'cURL Error: ' . curl_error($ch);
            $result->data = null;
            curl_close($ch);
            echo json_encode($result, JSON_PRETTY_PRINT);
            return;
        }
        
        $httpCode = curl_getinfo($ch, CURLINFO_HTTP_CODE);
        curl_close($ch);
        
        // HTTP 상태 코드 체크
        if ($httpCode !== 200) {
            $result->status = $httpCode;
            $result->message = "HTTP Error: {$httpCode}";
            $result->data = substr($response, 0, 500); // 응답의 일부만 로깅
            
            // Rate limit 에러인 경우 특별 처리
            if ($httpCode == 429 || strpos($response, 'TOO_MANY_REQUESTS') !== false) {
                $result->message = "Rate limit exceeded. Please try again later.";
                self::$requestDelay = min(10, self::$requestDelay * 2); // 지연 시간 증가
            }
            
            echo json_encode($result, JSON_PRETTY_PRINT);
            return;
        }

        // JSON 응답을 배열로 변환
        $naverBaseInfo = json_decode($response, true);

        if (!$naverBaseInfo) {
            $result->status = 400;
            $result->message = 'JSON 파싱 실패 또는 네이버 기본정보 호출 실패';
            $result->data = substr($response, 0, 500); // 응답의 일부만 로깅
            echo json_encode($result, JSON_PRETTY_PRINT);
            return;
        }

        $result->status = 200;
        $result->data = $naverBaseInfo;
        echo json_encode($result, JSON_PRETTY_PRINT);
    }

    public function getNaverKeyword($editedKeyword)
    {
        // Rate limiting 적용
        $this->rateLimit();
        
        // 세션 초기화 (쿠키 획득)
        $this->initializeSession();
        
        $keyword = $editedKeyword;
        $url = "https://new.land.naver.com/api/autocomplete?keyword=" . urlencode($keyword);
        
        // cURL 초기화
        $ch = curl_init();
        
        // cURL 옵션 설정 - 쿠키 포함
        curl_setopt($ch, CURLOPT_URL, $url);
        curl_setopt($ch, CURLOPT_RETURNTRANSFER, true);
        curl_setopt($ch, CURLOPT_SSL_VERIFYPEER, false);
        curl_setopt($ch, CURLOPT_SSL_VERIFYHOST, false);
        curl_setopt($ch, CURLOPT_TIMEOUT, 45);
        curl_setopt($ch, CURLOPT_CONNECTTIMEOUT, 30);
        curl_setopt($ch, CURLOPT_USERAGENT, 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36');
        curl_setopt($ch, CURLOPT_HTTPHEADER, $this->getCommonHeaders('https://new.land.naver.com'));
        curl_setopt($ch, CURLOPT_ENCODING, 'gzip, deflate');
        curl_setopt($ch, CURLOPT_HTTP_VERSION, CURL_HTTP_VERSION_1_1);
        curl_setopt($ch, CURLOPT_COOKIEJAR, self::$cookieJar); // 쿠키 저장
        curl_setopt($ch, CURLOPT_COOKIEFILE, self::$cookieJar); // 쿠키 사용

        // cURL 실행
        $response = curl_exec($ch);
        
        // 에러 체크
        if (curl_error($ch)) {
            error_log('cURL Error: ' . curl_error($ch));
            curl_close($ch);
            return [];
        }
        
        $httpCode = curl_getinfo($ch, CURLINFO_HTTP_CODE);
        curl_close($ch);
        
        // HTTP 상태 코드 체크
        if ($httpCode !== 200) {
            error_log("HTTP Error: {$httpCode}, Response: " . substr($response, 0, 500));
            
            // Rate limit 에러인 경우 지연 시간 증가
            if ($httpCode == 429 || strpos($response, 'TOO_MANY_REQUESTS') !== false) {
                self::$requestDelay = min(10, self::$requestDelay * 2);
                error_log("Rate limit detected, increasing delay to " . self::$requestDelay . " seconds");
            }
            
            return [];
        }

        // JSON 응답을 배열로 변환
        $keywordInfo = json_decode($response, true);

        if ($keywordInfo == null) {
            error_log("JSON Decode Error for response: " . substr($response, 0, 500));
            return [];
        } else {
            // 순회하면서 HTML 태그 제거 및 유니코드 디코드 처리
            foreach ($keywordInfo as &$item) {
                $item = strip_tags($item);
                // 유니코드 이스케이프 시퀀스 디코드 (예: \ucd08\uc804\ub3d9 -> 초전동)
                $item = json_decode('"' . $item . '"');
            }
            echo json_encode($keywordInfo, JSON_PRETTY_PRINT | JSON_UNESCAPED_UNICODE);
            return;
        }
    }

    public function getNaverRedirectUrl($naverKeyword)
    {
        // Rate limiting 적용
        $this->rateLimit();
        
        // 먼저 네이버 메인 페이지 방문하여 쿠키 획득
        $cookies = $this->getNaverCookies();
        
        // 검색어 URL 인코딩
        $encodedKeyword = urlencode($naverKeyword);
        $searchUrl = "https://m.land.naver.com/search/result/{$encodedKeyword}";

        // cURL 초기화
        $ch = curl_init();

        // cURL 옵션 설정 - 모바일 브라우저처럼 보이도록 설정 + 쿠키 포함
        curl_setopt($ch, CURLOPT_URL, $searchUrl);
        curl_setopt($ch, CURLOPT_RETURNTRANSFER, true);
        curl_setopt($ch, CURLOPT_HEADER, true);
        curl_setopt($ch, CURLOPT_NOBODY, true);  // 헤더만 가져오기
        curl_setopt($ch, CURLOPT_FOLLOWLOCATION, false); // 리다이렉트 자동으로 따라가지 않음
        curl_setopt($ch, CURLOPT_SSL_VERIFYPEER, false);
        curl_setopt($ch, CURLOPT_SSL_VERIFYHOST, false);
        curl_setopt($ch, CURLOPT_TIMEOUT, 30);
        curl_setopt($ch, CURLOPT_USERAGENT, 'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1');
        curl_setopt($ch, CURLOPT_HTTPHEADER, [
            'Accept: text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language: ko-KR,ko;q=0.9,en;q=0.8',
            'Accept-Encoding: gzip, deflate, br',
            'Referer: https://m.land.naver.com/',
            'Cache-Control: no-cache',
            'Upgrade-Insecure-Requests: 1',
            'Cookie: ' . $cookies
        ]);

        // cURL 실행 및 결과 저장
        $response = curl_exec($ch);
        $httpCode = curl_getinfo($ch, CURLINFO_HTTP_CODE);

        // 초기값 설정
        $result = [
            'success' => false,
            'redirect_url' => '',
            'complex_id' => 0
        ];
        
        // 에러 체크
        if (curl_error($ch)) {
            error_log('cURL Error in getNaverRedirectUrl: ' . curl_error($ch));
            curl_close($ch);
            return $result;
        }
        
        // 302 리다이렉트인 경우 처리
        if ($httpCode == 302 || $httpCode == 301 || $httpCode == 303 || $httpCode == 307 || $httpCode == 308) {
            // 헤더에서 Location 추출
            $headers = [];
            $headerText = substr($response, 0, curl_getinfo($ch, CURLINFO_HEADER_SIZE));

            // HTTP/2 헤더 형식과 일반 HTTP 헤더 형식 모두 처리 (대소문자 구분 없이)
            foreach (explode("\n", $headerText) as $headerLine) {
                $headerLine = trim($headerLine);
                // HTTP/2는 "location: " 형식으로 표시됨 (소문자)
                if (preg_match('/^location:\s*(.*)$/i', $headerLine, $matches)) {
                    // URL이 상대 경로로 시작하는 경우 기본 URL 추가
                    $locationUrl = trim($matches[1]);
                    if (strpos($locationUrl, '/') === 0) {
                        $locationUrl = 'https://m.land.naver.com' . $locationUrl;
                    }

                    $result['redirect_url'] = $locationUrl;
                    $result['success'] = true;

                    // 아파트 ID 추출 (상대 경로와 절대 경로 모두 처리)
                    if (preg_match('/\/complex\/info\/(\d+)/', $locationUrl, $idMatches)) {
                        $result['complex_id'] = intval($idMatches[1]);
                        $redirectUrl = "https://new.land.naver.com/complexes/" . $result['complex_id'] . "?tab=detail&rf=Y&a=APT:OPST:ABYG:JGC";
                        $result['redirect_url'] = $redirectUrl;
                    }

                    break;
                }
            }
        } else {
            error_log("Unexpected HTTP Code in getNaverRedirectUrl: {$httpCode}, Response: " . substr($response, 0, 500));
        }

        // cURL 종료
        curl_close($ch);

        return $result;
    }

    public function getNaverComplexIdFromApi($naverKeyword)
    {
        // 세션 초기화 (쿠키 획득)
        $this->initializeSession();
        
        // 검색어 URL 인코딩
        $encodedKeyword = urlencode($naverKeyword);
        $searchUrl = "https://new.land.naver.com/api/search?keyword={$encodedKeyword}";

        // cURL 초기화
        $ch = curl_init();

        // cURL 옵션 설정 - 쿠키 포함
        curl_setopt($ch, CURLOPT_URL, $searchUrl);
        curl_setopt($ch, CURLOPT_RETURNTRANSFER, true);
        curl_setopt($ch, CURLOPT_SSL_VERIFYPEER, false);
        curl_setopt($ch, CURLOPT_SSL_VERIFYHOST, false);
        curl_setopt($ch, CURLOPT_TIMEOUT, 45);
        curl_setopt($ch, CURLOPT_CONNECTTIMEOUT, 30);
        curl_setopt($ch, CURLOPT_USERAGENT, 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36');
        curl_setopt($ch, CURLOPT_HTTPHEADER, $this->getCommonHeaders('https://new.land.naver.com'));
        curl_setopt($ch, CURLOPT_ENCODING, 'gzip, deflate');
        curl_setopt($ch, CURLOPT_HTTP_VERSION, CURL_HTTP_VERSION_1_1);
        curl_setopt($ch, CURLOPT_COOKIEJAR, self::$cookieJar); // 쿠키 저장
        curl_setopt($ch, CURLOPT_COOKIEFILE, self::$cookieJar); // 쿠키 사용

        // cURL 실행 및 결과 저장
        $response = curl_exec($ch);
        
        // 초기값 설정
        $result = [
            'success' => false,
            'redirect_url' => '',
            'complex_id' => 0
        ];
        
        // 에러 체크
        if (curl_error($ch)) {
            error_log('cURL Error in getNaverComplexIdFromApi: ' . curl_error($ch));
            curl_close($ch);
            return $result;
        }
        
        $httpCode = curl_getinfo($ch, CURLINFO_HTTP_CODE);
        curl_close($ch);
        
        // HTTP 상태 코드 체크
        if ($httpCode !== 200) {
            error_log("HTTP Error in getNaverComplexIdFromApi: {$httpCode}, Response: " . substr($response, 0, 500));
            
            // Rate limit 에러인 경우 지연 시간 증가
            if ($httpCode == 429 || strpos($response, 'TOO_MANY_REQUESTS') !== false) {
                self::$requestDelay = min(10, self::$requestDelay * 2);
                error_log("Rate limit detected in getNaverComplexIdFromApi, increasing delay to " . self::$requestDelay . " seconds");
            }
            
            return $result;
        }

        $complexes = json_decode($response, true);

        if (!$complexes) {
            error_log("JSON Decode Error in getNaverComplexIdFromApi for response: " . substr($response, 0, 500));
            return $result;
        }

        // $naverKeyword를 " "로 구분해 동과 단지명을 추출
        $parts = explode(" ", $naverKeyword);
        $dong = $parts[0];
        $danjiNm = isset($parts[1]) ? $parts[1] : "";

        if (isset($complexes['complexes']) && is_array($complexes['complexes'])) {
            foreach ($complexes['complexes'] as $complex) {
                $cortarAddress = isset($complex['cortarAddress']) ? $complex['cortarAddress'] : '';
                $complexName = isset($complex['complexName']) ? $complex['complexName'] : '';
                $complexNo = isset($complex['complexNo']) ? $complex['complexNo'] : 0;
                
                // $danjiNm에 숫자를 포함한 n차가 포함되어있지않으면 $complexName에서도 n차가 없어야함
                if (!preg_match('/(\d+)(차|단지)/', $danjiNm, $matches) && preg_match('/(\d+)(차|단지)/', $complexName, $matches)) {
                    continue;
                }
                if (preg_match('/(\d+)(차|단지)/', $danjiNm, $matches) && !preg_match('/(\d+)(차|단지)/', $complexName, $matches)) {
                    continue;
                }
                if (strpos($cortarAddress, $dong) !== false && strpos($complexName, $danjiNm) !== false) {
                    $result['success'] = true;
                    $result['redirect_url'] = "https://new.land.naver.com/complexes/{$complexNo}?tab=detail&rf=Y&a=APT:OPST:ABYG:JGC";
                    $result['complex_id'] = $complexNo;
                    break;
                }
            }
        }

        return $result;
    }
}

// $_POST 대신 JSON 입력 받기
$input = json_decode(file_get_contents('php://input'), true);
$type = $input['type'];

// $_POST 값 검증 추가
if (!isset($input['type'])) {
    throw new \Exception("Type parameter is required");
}

// Post값으로 넘어오는 type에 따라 다른 메서드를 반환
$type = $input['type'];
switch ($type) {
    case 'getNaverBaseInfo':
        $complexId = $input['complexId'] ?? null;
        if (empty($complexId)) 
        {
            http_response_code(400);
            echo json_encode([
                'status' => 400,
                'message' => 'ComplexId is required'
            ]);
            exit;
        }
        else
        {
            $service = new NaverService();
            return $service->getNaverBaseInfo($complexId);
        }

    case 'getNaverKeyword':
        $keyword = $input['keyword'] ?? null;
        if (empty($keyword))
        {
            http_response_code(400);
            echo json_encode([
                'status' => 400,
                'message' => 'Keyword is required'
            ]);
            exit;
        }
        else
        {
            $service = new NaverService();
            return $service->getNaverKeyword($keyword);
        }

    case 'getNaverRedirectUrl':
        $naverKeyword = $input['naverKeyword'] ?? null;
        if (empty($naverKeyword))
        {
            http_response_code(400);
            echo json_encode([
                'status' => 400,
                'message' => 'NaverKeyword is required'
            ]);
            exit;
        }
        else
        {
            $service = new NaverService();
            $result = $service->getNaverRedirectUrl($naverKeyword);
            if (!$result['success']) {
                $result = $service->getNaverComplexIdFromApi($naverKeyword); // 재시도
            }
            echo json_encode($result);
            exit;
        }

    case 'getNaverComplexIdFromApi':
        $naverKeyword = $input['naverKeyword'] ?? null;
        if (empty($naverKeyword))
        {
            http_response_code(400);
            echo json_encode([
                'status' => 400,
                'message' => 'NaverKeyword is required'
            ]);
            exit;
        }
        else
        {
            $service = new NaverService();
            $result = $service->getNaverComplexIdFromApi($naverKeyword);
            echo json_encode($result);
            exit;
        }

    default:
        throw new \Exception("Invalid type provided");
}